"""The daily news job: fetch, ingest, analyse and sign in one container, then exit.

    python -m aegis.jobs.daily

It starts a throwaway Temporal development server (the Temporal CLI, held in memory) and
the normal worker in this process, so every article runs through the same
NewsIngestionWorkflow as the long-running stack, with its retries. Articles reach
ingestion directly instead of through the API over HTTP. The job waits for every
workflow, prints a JSON report and exits 0 only when everything it asked for finished.

Nothing survives the Temporal server: Postgres and the object store hold all state, and
an article an interrupted run left unfinished is submitted again on the next run.
"""

import argparse
import asyncio
import json
import logging
import shutil
import sys
import tempfile
import time
from collections.abc import Collection, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pydantic import BaseModel, computed_field
from sqlalchemy.orm import Session, sessionmaker
from temporalio.client import Client
from temporalio.service import RPCError
from temporalio.testing import WorkflowEnvironment

from aegis.domain.ids import new_id
from aegis.domain.models import Source
from aegis.ingestion.inputs import IngestionRequest, decode_content, decode_media
from aegis.ingestion.repository import IngestionRepository
from aegis.ingestion.runtime import make_service
from aegis.ingestion.submissions import TemporalSubmissions
from aegis.intelligence import subjects
from aegis.intelligence.pipeline import signature_id
from aegis.jobs.company_queries import company_queries, load_seeds, todays_queries
from aegis.normalization.article import parse_article
from aegis.observability.logging import configure_logging
from aegis.persistence.database import make_engine, session_factory
from aegis.providers.feeds import FeedHttp, FeedProvider, load_feeds, make_feed_client
from aegis.providers.models import (
    FEED_PROVIDERS,
    FILING_PROVIDERS,
    FetchOptions,
    ProviderName,
    ProviderRun,
)
from aegis.providers.persistence import ProviderStore
from aegis.providers.service import Acquisition, ProviderRunner
from aegis.security.keys import validate_key_id
from aegis.settings import Settings, get_settings
from apps.worker.main import build_worker

logger = logging.getLogger("aegis.jobs.daily")
# Provider outcomes that are not the job's fault: the day's budget is spent.
EXPECTED_SKIPS = frozenset({"daily_budget_reached"})
# A feed that keeps less than this share of the items it should is reported.
MIN_COVERAGE = 0.95
# Following the workflows (wait_for): how often to look, and how long to try Temporal.
POLL_SECONDS = 2.0
RPC_TIMEOUT = timedelta(seconds=15)
MAX_BACKOFF = 30.0
MAX_REFUSALS = 8  # in a row with nothing finishing: about two minutes of waits
SUBMIT_BACKOFF = (1.0, 2.0, 4.0, 8.0)


class JobReport(BaseModel):
    started_at: datetime
    finished_at: datetime
    run: ProviderRun
    # One run per company query (company_queries.py), in the order sent.
    company_queries: tuple[str, ...] = ()
    company_runs: tuple[ProviderRun, ...] = ()
    company_error: str | None = None
    # Articles an earlier run did not finish, which this one submitted again.
    news_resumed: int = 0
    news_error: str | None = None
    # Indian feeds (N1): None when job_india_enabled is off.
    india_run: ProviderRun | None = None
    india_error: str | None = None
    # Stored companies listed on NSE or BSE, when the Indian feeds are on. Under
    # subjects.COMPANY_LIST the company list is not loaded and no filing is linked.
    indian_companies: int | None = None
    # Filings stored by earlier runs that this one submitted, and those still waiting.
    filings_resumed: int = 0
    filings_waiting: int = 0
    # From job_coverage_strict: a shortfall on an exchange feed fails the run.
    coverage_strict: bool = False
    completed: int = 0
    already_done: int = 0
    # Workflows that ended without a signed document. Nothing else is a failure.
    failed: tuple[str, ...] = ()
    # Not finished when the job reached its time limit. The next run continues them.
    still_running: int = 0
    # Set when Temporal stayed out of reach and the wait was given up.
    temporal_error: str | None = None

    def feed_shortfalls(self, providers: Collection[str] = FEED_PROVIDERS) -> tuple[str, ...]:
        """One line per feed of these providers that lost items or could not be read."""
        lines = []
        for outcome in self.india_run.outcomes if self.india_run else ():
            for feed in outcome.feeds if outcome.provider in providers else ():
                if feed.error:
                    lines.append(f"{feed.feed}: not read ({feed.error})")
                elif feed.coverage is not None and (
                    feed.coverage < MIN_COVERAGE
                    or (feed.dropped and outcome.provider in FILING_PROVIDERS)
                ):
                    lines.append(
                        f"{feed.feed}: coverage {feed.coverage:.4f}, kept {feed.kept} of"
                        f" {feed.items - feed.excluded} ({feed.dropped} over the limit,"
                        f" {feed.skipped} malformed)"
                    )
        return tuple(lines)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def warnings(self) -> tuple[str, ...]:
        no_list = (
            (
                f"Indian company list not loaded ({self.indian_companies} listed companies"
                f" stored, at least {subjects.COMPANY_LIST} expected): filings are stored and"
                " signed without a company",
            )
            if self.indian_companies is not None and self.indian_companies < subjects.COMPANY_LIST
            else ()
        )
        waiting = (
            (f"{self.filings_waiting} stored filings wait for analysis",)
            if self.filings_waiting
            else ()
        )
        running = (
            (f"{self.still_running} articles still running when the job ended, not failed",)
            if self.still_running
            else ()
        )
        return no_list + self.feed_shortfalls() + waiting + running

    @property
    def ok(self) -> bool:
        providers_ok = all(
            outcome.status == "submitted" or outcome.error in EXPECTED_SKIPS
            for run in (self.run, *self.company_runs, *filter(None, [self.india_run]))
            for outcome in run.outcomes
        )
        return (
            providers_ok
            and not self.failed
            and self.company_error is None
            and self.news_error is None
            and self.india_error is None
            and self.temporal_error is None
            and not (self.coverage_strict and self.feed_shortfalls(FILING_PROVIDERS))
        )


class DirectGateway:
    """The two ingestion routes the provider runner calls, without the HTTP hop."""

    def __init__(self, repository: IngestionRepository, submissions: TemporalSubmissions) -> None:
        self.repository, self.submissions = repository, submissions

    async def request(self, method: str, path: str, body: Any = None) -> dict[str, Any]:
        if (method, path) == ("POST", "/api/v1/sources"):
            source = Source(
                source_id=new_id("src"),
                name=body["name"],
                kind=body["kind"],
                url=body.get("url"),
                created_at=datetime.now(UTC),
            )
            created = await asyncio.to_thread(self.repository.create_source, source)
            return {"source_id": created.source_id}
        if (method, path) == ("POST", "/api/v1/ingestions"):
            request = IngestionRequest.model_validate(body)
            # The same checks the API route makes before it starts a workflow.
            parse_article(decode_content(request), request.content_type)
            for media in request.media:
                decode_media(media)
            for delay in SUBMIT_BACKOFF:
                try:
                    return await self.submissions.submit(request)
                except RPCError as exc:
                    # Safe to repeat: the workflow id comes from the article.
                    logger.warning("temporal_submit_retry: %s", exc.status.name)
                    await asyncio.sleep(delay)
            return await self.submissions.submit(request)
        raise ValueError(f"unsupported gateway call {method} {path}")


@contextmanager
def signing_keys(settings: Settings) -> Iterator[Settings]:
    """Settings whose key directory holds the signing key from the environment, if given."""
    pem = settings.provenance_signing_key.get_secret_value()
    if not pem:
        yield settings
        return
    validate_key_id(settings.provenance_key_id)
    key = serialization.load_pem_private_key(pem.encode(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("AEGIS_PROVENANCE_SIGNING_KEY must be an Ed25519 private key")
    with tempfile.TemporaryDirectory(prefix="aegis-keys-") as directory:
        folder = Path(directory)
        folder.chmod(0o700)
        public = key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        for suffix, value in (("ed25519.key", pem.encode()), ("ed25519.pub", public)):
            path = folder / f"{settings.provenance_key_id}.{suffix}"
            path.touch(mode=0o600)
            path.write_bytes(value)
        yield settings.model_copy(update={"security_key_directory": folder})


def temporal_cli(settings: Settings) -> str:
    found = shutil.which(settings.temporal_cli_path)
    if not found:
        # Never download a server at run time: the image must carry a pinned CLI.
        raise FileNotFoundError(f"Temporal CLI not found: {settings.temporal_cli_path}")
    return found


def link_signed(store: ProviderStore, workflow_ids: Collection[str]) -> set[str]:
    """The workflows among these whose document is analysed and signed, now linked to it."""
    return store.link_signed({w: signature_id(w) for w in workflow_ids})


async def ended_badly(client: Client) -> set[str]:
    """Every workflow of this job's own server that ended without completing."""
    query = 'ExecutionStatus IN ("Failed", "TimedOut", "Terminated", "Canceled")'
    return {w.id async for w in client.list_workflows(query, rpc_timeout=RPC_TIMEOUT)}


@dataclass(frozen=True)
class Waited:
    completed: int = 0
    already_done: int = 0
    failed: tuple[str, ...] = ()
    running: tuple[str, ...] = ()
    # Why the wait was given up before its deadline: Temporal stayed out of reach.
    error: str | None = None


async def wait_for(
    client: Client, store: ProviderStore, workflow_ids: Collection[str], deadline: float
) -> Waited:
    """Follow the workflows until all have ended or ``deadline`` (time.monotonic) passes.

    What a filing's state is comes from what is stored, never from the wait. It is done when
    its document is signed, and failed only when Temporal says its workflow ended without
    that. Anything else is still running. One small request every few seconds asks for the
    failures. The job used to hold one long request per workflow, and with hundreds of them
    on one connection the client's HTTP/2 library closed it after about four minutes
    ("too_many_data_frames"), so finished filings were counted as failed.
    """
    already = await asyncio.to_thread(store.finished, workflow_ids)
    pending = set(workflow_ids) - already
    completed = refusals = 0
    failed: set[str] = set()
    error: str | None = None
    ask_at = 0.0
    while pending:
        bad: set[str] = set()
        if time.monotonic() >= ask_at:
            try:
                bad = pending & await ended_badly(client)
                refusals, ask_at = 0, 0.0
            except RPCError as exc:
                # The client reconnects by itself on its next request.
                refusals += 1
                ask_at = time.monotonic() + min(2.0**refusals, MAX_BACKOFF)
                logger.warning("temporal_unreachable: %s", exc.status.name)
        # Read after Temporal was asked: a signature always wins over a bad ending.
        signed = await asyncio.to_thread(link_signed, store, pending)
        completed += len(signed)
        failed |= bad - signed
        pending -= signed | bad
        if signed:
            refusals = 0  # Work goes on, so Temporal is only slow to answer.
        if refusals >= MAX_REFUSALS:
            error = "temporal_unreachable"
            break
        left = deadline - time.monotonic()
        if left <= 0:
            break
        if pending:
            await asyncio.sleep(min(POLL_SECONDS, left))
    return Waited(completed, len(already), tuple(sorted(failed)), tuple(sorted(pending)), error)


COMPANY_PROVIDER: ProviderName = "newsdata"


def planned_company_queries(settings: Settings, day: date) -> tuple[list[str], str | None]:
    """Today's company queries, and why there are none when the file cannot be read."""
    if settings.job_company_requests == 0 or settings.job_company_file is None:
        return [], None
    try:
        seeds = load_seeds(settings.job_company_file)
    except (OSError, ValueError) as exc:
        # The type only, as main() does: the general query's news still goes through.
        logger.error("company_file_unreadable", extra={"error": type(exc).__name__})
        return [], type(exc).__name__
    return todays_queries(company_queries(seeds), settings.job_company_requests, day), None


def stored_companies(sessions: sessionmaker[Session]) -> int:
    with sessions() as session:
        return subjects.indian_companies(session)


async def india_feeds(
    settings: Settings,
    runner: ProviderRunner,
    store: ProviderStore,
    gateway: DirectGateway,
    adapters: Mapping[str, Acquisition] | None,
) -> tuple[ProviderRun | None, str | None]:
    """One poll of each enabled Indian feed, when the setting is on."""
    if not settings.job_india_enabled:
        return None, None
    collectors = list(settings.job_india_providers)
    if settings.job_india_publisher_feeds and "rss" not in collectors:
        collectors.append("rss")
    names: list[ProviderName] = list(collectors)
    options = FetchOptions(query="india feeds", limit=1)
    if adapters is not None and all(name in adapters for name in names):
        return await runner.execute(names, options, gateway, adapters), None
    try:
        feeds = load_feeds(settings.job_india_feed_file).turn_on(settings.job_india_publisher_feeds)
    except (OSError, ValueError) as exc:
        logger.error("india_feed_file_unreadable", extra={"error": type(exc).__name__})
        return None, type(exc).__name__
    async with make_feed_client() as client:
        http = FeedHttp(client, feeds, store)
        built: dict[str, Acquisition] = {
            name: FeedProvider(name, feeds, http, settings.job_india_limit) for name in collectors
        }
        return await runner.execute(names, options, gateway, built), None


async def run(
    settings: Settings,
    adapters: Mapping[str, Acquisition] | None = None,
    *,
    india_only: bool = False,
) -> JobReport:
    started = datetime.now(UTC)
    # One limit for the whole job, so slow feeds leave less time to wait, not a later end.
    deadline = time.monotonic() + settings.job_timeout_seconds
    settings = settings.model_copy(update={"provenance_archive_enabled": False, "ai_strict": True})
    with signing_keys(settings) as settings:
        environment = await WorkflowEnvironment.start_local(
            namespace=settings.temporal_namespace,
            dev_server_existing_path=temporal_cli(settings),
            dev_server_log_level="error",
            ui=False,
        )
        service = make_service(settings)
        engine = make_engine(settings)
        try:
            sessions = session_factory(engine)
            store = ProviderStore(sessions)
            # An earlier run may have signed documents without linking them. They are done.
            unlinked = await asyncio.to_thread(store.unlinked_workflows)
            await asyncio.to_thread(link_signed, store, unlinked)
            # The server ends with this job, so its workflows need no limit of their own.
            submissions = TemporalSubmissions(settings, execution_timeout=None)
            submissions.client = environment.client
            async with build_worker(environment.client, settings, service):
                runner = ProviderRunner(
                    settings, store, resubmit_unfinished=True, deadline=deadline
                )
                gateway = DirectGateway(service.repository, submissions)
                if india_only:
                    report = ProviderRun(
                        run_id=str(uuid4()),
                        created_at=started,
                        completed_at=started,
                        status="submitted",
                    )
                    queries: list[str] = []
                    company_error: str | None = None
                else:
                    report = await runner.execute(
                        list(settings.job_providers),
                        FetchOptions(
                            query=settings.job_query,
                            limit=settings.job_limit,
                            country=settings.job_country,
                        ),
                        gateway,
                        adapters,
                    )
                    queries, company_error = planned_company_queries(settings, started.date())
                company_runs = []
                for query in queries:
                    if time.monotonic() >= deadline:
                        break
                    # The runner checks the provider's daily budget before each request.
                    company_runs.append(
                        await runner.execute(
                            [COMPANY_PROVIDER],
                            FetchOptions(query=query, limit=settings.job_limit),
                            gateway,
                            adapters,
                        )
                    )
                news: tuple[str, ...] = ()
                news_error: str | None = None
                if not india_only:
                    sent = {
                        workflow_id
                        for run in (report, *company_runs)
                        for outcome in run.outcomes
                        for workflow_id in outcome.workflow_ids
                    }
                    news, news_error = await runner.resume_news(gateway, sent)
                # Its own runner: only filings have an analysis budget.
                filings = ProviderRunner(
                    settings,
                    store,
                    resubmit_unfinished=True,
                    filing_budget=settings.job_india_analysis_limit,
                    deadline=deadline,
                )
                india, india_error = await india_feeds(settings, filings, store, gateway, adapters)
                workflow_ids = {
                    workflow_id
                    for run in (report, *company_runs, *filter(None, [india]))
                    for outcome in run.outcomes
                    for workflow_id in outcome.workflow_ids
                }
                resumed: tuple[str, ...] = ()
                waiting = 0
                companies: int | None = None
                if settings.job_india_enabled:
                    companies = await asyncio.to_thread(stored_companies, sessions)
                    resumed, resume_error = await filings.resume_filings(gateway, workflow_ids)
                    india_error = india_error or resume_error
                    waiting = await asyncio.to_thread(store.waiting_filings)
                waited = await wait_for(
                    environment.client, store, workflow_ids.union(news, resumed), deadline
                )
            # The worker has stopped. What it signed while stopping is done too.
            late = await asyncio.to_thread(link_signed, store, waited.running)
        finally:
            service.repository.close()
            engine.dispose()
            await environment.shutdown()
    return JobReport(
        started_at=started,
        finished_at=datetime.now(UTC),
        run=report,
        company_queries=tuple(queries),
        company_runs=tuple(company_runs),
        company_error=company_error,
        news_resumed=len(news),
        news_error=news_error,
        india_run=india,
        india_error=india_error,
        indian_companies=companies,
        filings_resumed=len(resumed),
        filings_waiting=waiting,
        coverage_strict=settings.job_coverage_strict,
        completed=waited.completed + len(late),
        already_done=waited.already_done,
        failed=waited.failed,
        still_running=len(waited.running) - len(late),
        temporal_error=waited.error,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="The daily news job.")
    parser.add_argument(
        "--india-only",
        action="store_true",
        help="poll only the Indian feeds (turns them on for this run); skip the providers",
    )
    args = parser.parse_args(argv)
    settings = get_settings()
    if args.india_only:
        settings = settings.model_copy(update={"job_india_enabled": True})
    configure_logging(settings.log_file)
    try:
        report = asyncio.run(run(settings, india_only=args.india_only))
    except Exception as exc:
        # The type only: messages from HTTP and key handling may carry secrets.
        print(json.dumps({"ok": False, "error": type(exc).__name__}), file=sys.stderr)
        return 1
    for warning in report.warnings:
        logger.warning("daily_job_coverage: %s", warning)
    # One line per filing would bury the report; provider_runs keeps the ids.
    values = report.model_dump(
        mode="json", exclude={"india_run": {"outcomes": {"__all__": {"workflow_ids"}}}}
    )
    print(json.dumps({"ok": report.ok, "warnings": values.pop("warnings"), **values}, indent=2))
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
