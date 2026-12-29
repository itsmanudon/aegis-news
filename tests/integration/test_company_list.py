"""Indian filings before the company list is loaded, and names that only look alike.

While Aegis stores under 1,000 entities the resolver also scores near-miss spellings, and a
name can be unique only because its real owner is not stored yet. Neither may link a filing.
"""
# ruff: noqa: F811 -- pytest imports the disposable-schema fixture by name.

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from aegis.entities.registry import InstrumentSeed, register
from aegis.ingestion.service import IngestionService
from aegis.intelligence.engine import build_engine
from aegis.intelligence.pipeline import AnalysisPipeline, stable_id
from aegis.intelligence.subjects import filing_subject
from aegis.jobs.daily import run as run_job
from aegis.jobs.reanalyse import reanalyse
from aegis.persistence.database import session_factory
from aegis.persistence.models import AnalysisRow, DocumentRow
from aegis.providers.feeds import FeedHttp, FeedProvider, load_feeds
from aegis.providers.persistence import ProviderStore
from apps.worker.intelligence_activities import IntelligenceActivities
from tests.ingestion.test_pipeline import MemoryStorage, repository  # noqa: F401
from tests.integration.test_daily_job import CLI, job_settings  # noqa: F401
from tests.integration.test_entity_linking_db import document, filing, seed, source
from tests.integration.test_first_analysis import seed as seed_fixture_companies
from tests.unit.test_india_feeds import Server

pytestmark = [pytest.mark.integration, pytest.mark.database]


def add(session, *names, venue=None) -> None:
    listings = [{"identifier": f"C{n}", "venue": venue} for n in range(len(names))]
    register(
        session,
        [
            InstrumentSeed.model_validate({"name": name, "listings": [listing] if venue else []})
            for name, listing in zip(names, listings, strict=True)
        ],
        datetime.now(UTC),
    )


async def linked(repository, document_id) -> tuple[list[str], set[str]]:
    """The entity ids the text and the link analysis gave a document, on a first analysis."""
    worker = IntelligenceActivities(
        IngestionService(repository, MemoryStorage(), "test"),
        build_engine("offline"),
        AnalysisPipeline(repository, None, "local"),  # type: ignore[arg-type]
    )
    run_key = f"run-{document_id}"
    for task in ("entities", "resolution", "linking"):
        result = await worker.analyze(task, document_id, run_key, "test")
        assert result["status"] == "completed" or result["reason"] == "NoPredictions"
    with repository.sessions() as session:
        rows = {
            task: session.get(AnalysisRow, stable_id("ana", f"{run_key}:{task}"))
            for task in ("resolution", "linking")
        }
        found = {task: [o["entity_id"] for o in r.outputs] if r else [] for task, r in rows.items()}
    return found["linking"], {entity for entity in found["resolution"] if entity}


RAIN = "Rain Industries Limited: Agreement"
RAIN_TEXT = "Rain Industries Limited has informed the Exchange about an agreement."


@pytest.mark.usefixtures("small_company_list")
@pytest.mark.parametrize("partner", ["", " with Reliance Industries Limited"])
async def test_a_filing_never_links_a_name_that_only_looks_alike(repository, partner):
    """Rain Industries became Reliance Industries: alike enough for the loose matcher."""
    with repository.sessions.begin() as session:
        seed(session)
        add(session, "Reliance Industries Limited")
        company = filing(company="Rain Industries Limited")
        filed = document(session, 1, RAIN + partner, RAIN_TEXT, company, "live:nse_filings:")
        news = document(session, 2, RAIN, RAIN_TEXT, key="live:newsdata:")
    links, resolved = await linked(repository, filed)
    # Named in full it is a mention. Its near-namesake is nobody, in headline and text.
    assert len(links) == (1 if partner else 0) and not resolved
    # News keeps the loose matcher of a small set (docs/instruments.md).
    links, resolved = await linked(repository, news)
    assert len(links) == 1 and resolved == set(links)


async def test_without_the_list_a_filing_is_not_linked_even_to_an_exact_name(repository):
    """Only the US company is stored, so "Pfizer" is its name alone until the list is in."""
    with repository.sessions.begin() as session:
        source(session)
        add(session, "Pfizer Inc.")
        company = filing(company="Pfizer Limited")
        text = "Pfizer Limited has informed the Exchange about a dividend."
        filed = document(session, 1, "Pfizer Limited: Dividend", text, company)
        # The name alone would have named the wrong company.
        assert filing_subject(session, company) is not None
    assert await linked(repository, filed) == ([], set())


def analyses(engine, kind) -> dict[str, list[dict]]:
    with session_factory(engine)() as session:
        rows = session.scalars(
            select(AnalysisRow)
            .where(AnalysisRow.analysis_type == kind)
            .order_by(AnalysisRow.created_at)
        )
        return {row.document_id: row.outputs for row in rows}


@pytest.mark.skipif(not CLI, reason="needs the Temporal CLI")
async def test_the_job_reports_a_missing_list_and_reanalysis_links_the_filings_later(job_settings):
    settings, engine = job_settings
    sessions = session_factory(engine)
    seed_fixture_companies(sessions)  # 11 companies: no list
    names = ["nse_filings", "bse_filings"]
    settings = settings.model_copy(update={"job_india_enabled": True, "job_india_providers": names})
    feeds = load_feeds(Path("data/feeds/india.json"))

    async def poll():
        async with httpx.AsyncClient(transport=httpx.MockTransport(Server())) as client:
            http = FeedHttp(client, feeds, ProviderStore(sessions))
            adapters = {name: FeedProvider(name, feeds, http, 50) for name in names}
            return await run_job(settings, adapters, india_only=True)

    report = await poll()
    assert report.ok and report.completed == 14, report
    assert report.indian_companies == 3
    assert report.warnings == (
        "Indian company list not loaded (3 listed companies stored, at least 1000 expected):"
        " filings are stored and signed without a company",
    )
    with sessions() as session:
        stored = list(session.scalars(select(DocumentRow.document_id)))
        assert all(session.scalars(select(DocumentRow.last_signed_at)))
    assert len(stored) == 14 and analyses(engine, "entity_link") == {}
    assert not any(
        o["entity_id"] for v in analyses(engine, "entity_resolution").values() for o in v
    )

    with sessions.begin() as session:
        add(session, *(f"Listed Company {n}" for n in range(1000)), venue="XNSE")
    assert set((await reanalyse(settings, stored)).values()) == {"signed"}
    methods = [o["method"] for v in analyses(engine, "entity_link").values() for o in v]
    assert (methods.count("scrip_code"), methods.count("company_name")) == (3, 10)
    after = await poll()
    assert after.indian_companies == 1003 and after.warnings == ()
