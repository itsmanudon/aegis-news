"""What the daily job says of its filings when Temporal drops, stalls or runs out of time.

On 29 Dec 2026 two of four local runs with over 1,000 filings reported 892 and 736 of them as
failed, all analysed and signed. The state of a filing now comes from what is stored.
"""

import asyncio
import contextlib
import time
from datetime import timedelta
from urllib.parse import urlsplit

import pytest
from sqlalchemy import func, select, update
from temporalio.client import Client, WorkflowHandle
from temporalio.service import RPCError, RPCStatusCode

from aegis.intelligence.errors import InvalidPrediction
from aegis.intelligence.pipeline import AnalysisPipeline
from aegis.jobs import daily
from aegis.jobs.daily import run
from aegis.persistence.models import AnalysisRow, DocumentRow
from aegis.providers.feeds import feed_time
from aegis.providers.models import ExternalNewsRecord, FetchBatch, Filing
from aegis.providers.persistence import ProviderArticleRow
from aegis.security.persistence import SignedManifestRow
from tests.integration.test_daily_job import CLI, count, job_settings  # noqa: F401

# ruff: noqa: F811 -- pytest imports the job's fixture by name.
pytestmark = [
    pytest.mark.integration,
    pytest.mark.database,
    pytest.mark.skipif(not CLI, reason="needs the Temporal CLI"),
]
# What Temporal's client raised in both runs.
DROPPED = "h2 protocol error: http2 error"


class Filings:
    def __init__(self, *numbers):
        self.numbers = numbers

    async def fetch(self, query, limit, country=None):
        return FetchBatch(
            records=tuple(
                ExternalNewsRecord(
                    provider="bse_filings",
                    provider_item_id=f"XBOM:{n}",
                    publisher_name="BSE",
                    publisher_url="https://www.bseindia.com",
                    article_url=f"https://www.bseindia.com/{n}.pdf",
                    title=f"Synthetic Company {n} Ltd: Board Meeting Intimation",
                    description="Synthetic filing text.",
                    published_at=feed_time("11-Dec-2026 14:56:47"),
                    filing=Filing(
                        venue="XBOM",
                        feed="bse-announcements",
                        category="BSE Announcements",
                        company=f"Synthetic Company {n} Ltd",
                    ),
                )
                for n in self.numbers
            )
        )


@pytest.fixture
def night(job_settings, monkeypatch):
    settings, engine = job_settings
    monkeypatch.setattr("aegis.intelligence.subjects.COMPANY_LIST", 0)
    monkeypatch.setattr(daily, "POLL_SECONDS", 0.2, raising=False)

    async def poll(*numbers, limit=100, seconds=60):
        values = {
            "job_india_enabled": True,
            "job_india_providers": ["bse_filings"],
            "job_india_analysis_limit": limit,
            "job_timeout_seconds": seconds,
        }
        changed = settings.model_copy(update=values)
        return await run(changed, {"bse_filings": Filings(*numbers)}, india_only=True)

    poll.engine = engine
    return poll


@pytest.fixture
def submissions(monkeypatch) -> list[str]:
    """The workflow id of every submission that reaches Temporal."""
    sent: list[str] = []
    start = Client.start_workflow

    async def counted(self, *args, **options):
        sent.append(options["id"])
        return await start(self, *args, **options)

    monkeypatch.setattr(Client, "start_workflow", counted)
    return sent


def refused(times: float):
    """A client method that is dropped ``times`` times, then works."""
    left = times

    def wrap(method):
        def call(self, *args, **options):
            nonlocal left
            if left > 0:
                left -= 1
                raise RPCError(DROPPED, RPCStatusCode.RESOURCE_EXHAUSTED, b"")
            return method(self, *args, **options)

        return call

    return wrap


def drop_requests(monkeypatch, times: float) -> None:
    drop = refused(times)
    monkeypatch.setattr(WorkflowHandle, "result", drop(WorkflowHandle.result))
    monkeypatch.setattr(Client, "list_workflows", drop(Client.list_workflows))


async def test_dropped_requests_fail_no_filing_that_was_analysed(night, monkeypatch):
    drop_requests(monkeypatch, 3)
    report = await night(1, 2, 3)
    assert (report.completed, report.failed, report.still_running) == (3, (), 0)
    assert report.ok and report.temporal_error is None
    assert count(night.engine, SignedManifestRow.__table__) == 3


class Proxy:
    """Between the job and its Temporal server: ``cut`` closes every open connection."""

    def __init__(self, target: str) -> None:
        parts = urlsplit("//" + target)
        self.target = (parts.hostname, parts.port)
        self.open: set[asyncio.StreamWriter] = set()
        self.refusing = False
        self.cuts = 0

    async def __aenter__(self):
        self.server = await asyncio.start_server(self.accept, "127.0.0.1", 0)
        self.address = f"127.0.0.1:{self.server.sockets[0].getsockname()[1]}"
        return self

    async def __aexit__(self, *_):
        self.server.close()
        self.cut()

    def cut(self) -> None:
        self.cuts += bool(self.open)
        for writer in tuple(self.open):
            writer.transport.abort()

    async def accept(self, reader, writer):
        if self.refusing:
            writer.transport.abort()
            return
        upstream_reader, upstream_writer = await asyncio.open_connection(*self.target)
        pair = {writer, upstream_writer}
        self.open |= pair

        async def copy(source, sink):
            with contextlib.suppress(OSError):
                while data := await source.read(65536):
                    sink.write(data)
                    await sink.drain()

        await asyncio.wait(
            [
                asyncio.create_task(copy(reader, upstream_writer)),
                asyncio.create_task(copy(upstream_reader, writer)),
            ],
            return_when=asyncio.FIRST_COMPLETED,
        )
        self.open -= pair
        for end in pair:
            end.transport.abort()


async def test_a_connection_cut_mid_run_is_opened_again_and_fails_no_filing(night, monkeypatch):
    """The worker, the submissions and the wait all use the connection that is cut."""
    start_local = daily.WorkflowEnvironment.start_local
    proxies = []

    class Cut:
        def __init__(self, env, proxy, client, cutter):
            self.env, self.proxy, self.client, self.cutter = env, proxy, client, cutter

        async def shutdown(self):
            self.cutter.cancel()
            await self.proxy.__aexit__()
            await self.env.shutdown()

    async def start(**options):
        env = await start_local(**options)
        proxy = await Proxy(env.client.service_client.config.target_host).__aenter__()
        proxies.append(proxy)
        client = await Client.connect(proxy.address, namespace=options["namespace"])

        async def cutter():
            while count(night.engine, AnalysisRow.__table__) < 5:
                await asyncio.sleep(0.05)
            for _ in range(3):
                proxy.refusing = True
                proxy.cut()
                await asyncio.sleep(1)
                proxy.refusing = False
                await asyncio.sleep(1)

        return Cut(env, proxy, client, asyncio.create_task(cutter()))

    monkeypatch.setattr(daily.WorkflowEnvironment, "start_local", start)
    report = await night(*range(40), seconds=20)
    assert proxies[0].cuts >= 1
    # Temporal hands a step whose task was lost with the connection out again only after that
    # step's own time limit, so a few filings may still be running here.
    assert report.failed == () and report.ok, report
    assert report.completed >= 30 and report.completed + report.still_running == 40
    monkeypatch.undo()
    monkeypatch.setattr("aegis.intelligence.subjects.COMPANY_LIST", 0)
    after = await night()
    assert (after.completed, after.filings_resumed) == (report.still_running,) * 2
    assert count(night.engine, SignedManifestRow.__table__) == 40


async def test_signed_filings_left_unlinked_are_not_submitted_again_the_next_night(
    night, submissions
):
    """What the false failures left behind: signed documents their articles do not name."""
    first = await night(1, 2, 3)
    assert first.completed == 3
    with night.engine.begin() as connection:
        connection.execute(update(ProviderArticleRow.__table__).values(document_id=None))
    submissions.clear()
    # The feed still lists the three, and there is room for two filings: both go to new ones.
    second = await night(1, 2, 3, 4, 5, limit=2)
    assert len(submissions) == 2
    assert (second.completed, second.already_done, second.filings_resumed) == (2, 3, 0)
    assert second.filings_waiting == 0 and second.ok
    assert count(night.engine, DocumentRow.__table__) == 5
    assert count(night.engine, SignedManifestRow.__table__) == 5


async def test_a_filing_listed_twice_is_submitted_once_and_takes_one_place(night, submissions):
    report = await night(1, 1, 2, limit=2)
    assert len(submissions) == 2 and report.completed == 2


async def test_at_the_time_limit_the_rest_is_still_running_and_the_next_run_finishes_it(
    night, monkeypatch
):
    sign = AnalysisPipeline.sign

    def slow(self, document_id, *args):
        if "Company 2" in self.repository.get_document(document_id).title:
            time.sleep(4)
            raise ConnectionError("cut off")
        return sign(self, document_id, *args)

    with monkeypatch.context() as patch:
        patch.setattr(AnalysisPipeline, "sign", slow)
        began = time.monotonic()
        report = await night(1, 2, 3, seconds=6)
        # The limit is the whole job's. Stopping waits only for the step in progress.
        assert time.monotonic() - began < 6 + 4 + 5
    assert (report.completed, report.failed, report.still_running) == (2, (), 1)
    assert report.ok, report
    assert report.warnings == ("1 articles still running when the job ended, not failed",)

    after = await night()  # the feed lists nothing new
    assert (after.completed, after.filings_resumed, after.still_running) == (1, 1, 0)
    with night.engine.connect() as connection:
        repeated = select(AnalysisRow.document_id, AnalysisRow.analysis_type).group_by(
            AnalysisRow.document_id, AnalysisRow.analysis_type
        )
        # The analyses already stored were used, not made again.
        assert not connection.execute(repeated.having(func.count() > 1)).all()


class News:
    """A provider's articles for one night. The next night's search does not return them."""

    def __init__(self, *numbers):
        self.numbers = numbers

    async def fetch(self, query, limit, country=None):
        return FetchBatch(
            records=tuple(
                ExternalNewsRecord(
                    provider="newsdata",
                    provider_item_id=f"news-{n}",
                    title=f"Synthetic Company {n} reports results",
                    description="Synthetic news text.",
                    article_url=f"https://publisher.test/{n}",
                    publisher_name="Synthetic Publisher",
                )
                for n in self.numbers
            )
        )


async def test_news_still_running_at_the_time_limit_is_finished_the_next_night(
    job_settings, monkeypatch, submissions
):
    """With the Indian feeds off, as in production, and the article gone from the search."""
    settings, engine = job_settings
    monkeypatch.setattr(daily, "POLL_SECONDS", 0.2)
    sign = AnalysisPipeline.sign

    def slow(self, document_id, *args):
        if "Company 2" in self.repository.get_document(document_id).title:
            time.sleep(4)
            raise ConnectionError("cut off")
        return sign(self, document_id, *args)

    with monkeypatch.context() as patch:
        patch.setattr(AnalysisPipeline, "sign", slow)
        short = settings.model_copy(update={"job_timeout_seconds": 6})
        first = await run(short, {"newsdata": News(1, 2, 3)})
    assert (first.completed, first.failed, first.still_running) == (2, (), 1) and first.ok

    submissions.clear()
    second = await run(settings, {"newsdata": News()})
    assert len(submissions) == 1  # only the unfinished one
    assert (second.completed, second.news_resumed, second.still_running) == (1, 1, 0)
    assert second.ok, second
    assert count(engine, SignedManifestRow.__table__) == 3
    with engine.connect() as connection:
        repeated = select(AnalysisRow.document_id, AnalysisRow.analysis_type).group_by(
            AnalysisRow.document_id, AnalysisRow.analysis_type
        )
        assert not connection.execute(repeated.having(func.count() > 1)).all()

    submissions.clear()
    third = await run(settings, {"newsdata": News()})
    assert submissions == [] and (third.completed, third.news_resumed) == (0, 0) and third.ok

    # Not for ever: an article older than three days is left.
    with engine.begin() as connection:
        connection.execute(
            update(ProviderArticleRow.__table__).values(
                document_id=None,
                workflow_id=ProviderArticleRow.article_id,
                acquired_at=ProviderArticleRow.acquired_at - timedelta(days=4),
            )
        )
    assert (await run(settings, {"newsdata": News()})).news_resumed == 0
    assert submissions == []


async def test_no_filing_is_submitted_after_the_time_limit(night, submissions):
    report = await night(1, 2, seconds=0)
    assert submissions == [] and count(night.engine, ProviderArticleRow.__table__) == 2
    assert (report.filings_waiting, report.still_running) == (2, 0) and report.ok


async def test_a_workflow_that_really_fails_is_the_only_failure(night, monkeypatch):
    context = AnalysisPipeline.linking_context

    def broken(self, document_id, run_key):
        if "Company 2" in self.repository.get_document(document_id).title:
            raise InvalidPrediction("synthetic")
        return context(self, document_id, run_key)

    monkeypatch.setattr(AnalysisPipeline, "linking_context", broken)
    drop_requests(monkeypatch, 2)
    report = await night(1, 2, 3)
    assert (report.completed, len(report.failed), report.still_running) == (2, 1, 0)
    assert not report.ok


async def test_temporal_gone_for_good_is_the_jobs_failure_not_the_filings(night, monkeypatch):
    def stuck(self, *args):
        time.sleep(2)
        raise ConnectionError("no database")

    monkeypatch.setattr(AnalysisPipeline, "sign", stuck)
    monkeypatch.setattr(daily, "MAX_BACKOFF", 0.1, raising=False)
    drop_requests(monkeypatch, float("inf"))
    report = await night(1)
    assert report.failed == () and report.still_running == 1
    assert report.temporal_error == "temporal_unreachable" and not report.ok
