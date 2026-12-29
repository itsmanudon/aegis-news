"""A filing's first analysis, in the daily job's order (issue #39).

The job collects and submits every item, analyses the documents, and only then writes
``provider_articles.document_id``. Nothing here links an article before its analysis.
"""
# ruff: noqa: F811 -- pytest imports the disposable-schema fixture by name.

from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select, update

from aegis.domain.models import EntityLinkResult, IndiaEventResult, NoveltyResult
from aegis.entities.registry import InstrumentSeed, Listing, register
from aegis.ingestion.inputs import IngestionRequest
from aegis.ingestion.service import IngestionService
from aegis.ingestion.submissions import workflow_identity
from aegis.intelligence.engine import build_engine
from aegis.intelligence.persistence import from_row
from aegis.intelligence.pipeline import AnalysisPipeline, stable_id
from aegis.intelligence.subjects import filing_of
from aegis.jobs.daily import DirectGateway
from aegis.jobs.daily import run as run_job
from aegis.persistence.database import session_factory
from aegis.persistence.models import AnalysisRow
from aegis.providers.feeds import FeedHttp, FeedProvider, load_feeds
from aegis.providers.models import ExternalNewsRecord, FetchBatch, FetchOptions, Filing
from aegis.providers.persistence import ProviderArticleRow, ProviderEvidenceRow, ProviderStore
from aegis.providers.service import ProviderRunner
from aegis.settings import Settings
from apps.worker.intelligence_activities import IntelligenceActivities
from tests.ingestion.test_pipeline import MemoryStorage, repository  # noqa: F401
from tests.integration.test_daily_job import CLI, job_settings  # noqa: F401
from tests.unit.test_india_feeds import Server

pytestmark = [
    pytest.mark.integration,
    pytest.mark.database,
    pytest.mark.usefixtures("small_company_list"),
]

# The fixtures' companies as the exchanges name them, with the BSE codes the fixtures give.
# Tata Capital Housing Finance has debt listed only, so the real list leaves it out too.
COMPANIES = {
    "Medi Assist Healthcare Services Limited": "544088",
    "Mukka Proteins Limited": "544135",
    "Bayer CropScience Limited": "506285",
    "Info Edge (India) Limited": None,
    "Gammon India Limited": None,
    "HDB Financial Services Limited": None,
    "Mason Infratech Limited": None,
    "Milkfood Limited": None,
    "Patanjali Foods Limited": None,
    "Ravindra Energy Limited": None,
    "Mangalam Worldwide Limited": None,
}


class Submitted:
    """Takes submissions as Temporal does: it returns an id and runs nothing yet."""

    def __init__(self):
        self.requests: dict[str, IngestionRequest] = {}

    async def submit(self, request):
        workflow_id = workflow_identity(request)
        self.requests[workflow_id] = request
        return {"workflow_id": workflow_id}


class Job:
    """The daily job's steps without Temporal: collect and submit, analyse, then link."""

    def __init__(self, repository):
        self.repository, self.store = repository, ProviderStore(repository.sessions)
        self.service = IngestionService(repository, MemoryStorage(), "test")
        self.pipeline = AnalysisPipeline(repository, None, "local")
        self.worker = IntelligenceActivities(self.service, build_engine("offline"), self.pipeline)

    async def collect(self, adapters) -> dict[str, IngestionRequest]:
        submitted = Submitted()
        runner = ProviderRunner(Settings(_env_file=None), self.store, resubmit_unfinished=True)
        run = await runner.execute(
            list(adapters),
            FetchOptions(query="india feeds", limit=1),
            DirectGateway(self.repository, submitted),
            adapters,
        )
        assert [outcome.status for outcome in run.outcomes] == ["submitted"] * len(adapters)
        return submitted.requests

    async def ingest(self, request) -> str:
        ingestion_id = await self.service.prepare(request)
        document = await self.service.normalize(ingestion_id)
        return self.service.complete(ingestion_id, document).document_id

    async def analyse(self, document_id, run_key) -> None:
        for task in ("entities", "resolution", "linking", "india_events", "novelty"):
            result = await self.worker.analyze(task, document_id, run_key, "test")
            # A document that names no known company has nothing to link.
            assert result["status"] == "completed" or result["reason"] == "NoPredictions"

    def outputs(self, run_key, task):
        with self.repository.sessions() as session:
            row = session.get(AnalysisRow, stable_id("ana", f"{run_key}:{task}"))
            return from_row(row).outputs if row else ()

    def filing(self, document_id):
        return self.pipeline.filing(document_id)[1]

    def linked_filings(self) -> dict[str, dict]:
        """Each document's stored filing by the finished link, read without ``filing_of``."""
        with self.repository.sessions() as session:
            return {
                document_id: metadata["filing"]
                for document_id, metadata in session.execute(
                    select(ProviderArticleRow.document_id, ProviderEvidenceRow.metadata_value).join(
                        ProviderEvidenceRow,
                        ProviderEvidenceRow.article_id == ProviderArticleRow.article_id,
                    )
                )
                if metadata.get("filing")
            }


class Records:
    def __init__(self, *records):
        self.records = records

    async def fetch(self, query, limit, country=None):
        return FetchBatch(records=self.records)


def seed(sessions) -> None:
    with sessions.begin() as session:
        register(
            session,
            [
                InstrumentSeed(
                    name=name,
                    listings=(Listing(identifier=code, venue="XBOM"),) if code else (),
                )
                for name, code in COMPANIES.items()
            ],
            datetime.now(UTC),
        )


async def first_run(repository) -> dict:
    """What the first analysis of every recorded NSE and BSE filing found."""
    seed(repository.sessions)
    job = Job(repository)
    feeds = load_feeds(Path("data/feeds/india.json"))
    async with httpx.AsyncClient(transport=httpx.MockTransport(Server())) as client:
        http = FeedHttp(client, feeds, job.store)
        requests = await job.collect(
            {name: FeedProvider(name, feeds, http, 50) for name in ("nse_filings", "bse_filings")}
        )
    documents = {run_key: await job.ingest(request) for run_key, request in requests.items()}
    found = {}
    for run_key, document_id in documents.items():
        await job.analyse(document_id, run_key)
        found[document_id] = job.filing(document_id)
    for run_key, document_id in documents.items():
        job.store.completed(run_key, document_id)
    links = {
        document_id: [
            (link.basis, link.method)
            for link in job.outputs(run_key, "linking")
            if isinstance(link, EntityLinkResult) and link.relevance == 100
        ]
        for run_key, document_id in documents.items()
    }
    events = {
        document_id: [
            (event.label, event.rule)
            for event in job.outputs(run_key, "india_events")
            if isinstance(event, IndiaEventResult)
        ]
        for run_key, document_id in documents.items()
    }
    joined = [
        document_id
        for run_key, document_id in documents.items()
        if any(
            isinstance(row, NoveltyResult) and row.entity_id and row.earlier
            for row in job.outputs(run_key, "novelty")
        )
    ]
    return {
        "stored": job.linked_filings(),
        "found": found,
        "links": links,
        "events": events,
        "joined": joined,
    }


async def test_first_analysis_uses_every_recorded_filings_own_metadata(repository):
    run = await first_run(repository)
    assert len(run["stored"]) == 14
    # Its own, for each: two Gammon results share a company and a link, for example.
    assert run["found"] == run["stored"]

    links = [link for rows in run["links"].values() for link in rows]
    assert links.count(("filing", "scrip_code")) == 3  # every BSE filing
    assert links.count(("filing", "company_name")) == 10
    assert [basis for basis, _ in links].count("headline") == 0
    rules = [rule for rows in run["events"].values() for _, rule in rows]
    assert rules.count("exchange_feed") == 6
    assert rules.count("exchange_category") == 5


@pytest.mark.skipif(not CLI, reason="needs the Temporal CLI")
async def test_the_real_job_links_and_types_new_filings_by_their_metadata(job_settings):
    settings, engine = job_settings
    sessions = session_factory(engine)
    seed(sessions)
    names = ["nse_filings", "bse_filings"]
    settings = settings.model_copy(update={"job_india_enabled": True, "job_india_providers": names})
    feeds = load_feeds(Path("data/feeds/india.json"))
    async with httpx.AsyncClient(transport=httpx.MockTransport(Server())) as client:
        http = FeedHttp(client, feeds, ProviderStore(sessions))
        adapters = {name: FeedProvider(name, feeds, http, 50) for name in names}
        report = await run_job(settings, adapters, india_only=True)
    assert report.ok and report.completed == 14, report
    with sessions() as session:
        outputs = [output for row in session.scalars(select(AnalysisRow)) for output in row.outputs]
    methods = [o["method"] for o in outputs if o["result_type"] == "entity_link"]
    assert (methods.count("scrip_code"), methods.count("company_name")) == (3, 10)
    rules = [o["rule"] for o in outputs if o["result_type"] == "india_event"]
    assert (rules.count("exchange_feed"), rules.count("exchange_category")) == (6, 5)


def record(provider, item, title, url, filing=None) -> ExternalNewsRecord:
    return ExternalNewsRecord(
        provider=provider,
        provider_item_id=item,
        # One publisher for all, so the source never tells two items apart.
        publisher_name="Exchange",
        publisher_url="https://exchange.test",
        article_url=url,
        title=title,
        description="Synthetic text.",
        published_at=datetime.now(UTC) - timedelta(hours=1),
        filing=filing,
    )


def filed(venue, category, code=None) -> Filing:
    return Filing(
        venue=venue,
        feed="nse-announcements" if venue == "XNSE" else "bse-announcements",
        category=category,
        company="Medi Assist Healthcare Services Limited",
        scrip_code=code,
    )


async def test_items_that_look_alike_each_keep_their_own_filing(repository):
    """Same source, headline and link everywhere: only the item's own identity differs."""
    job = Job(repository)
    title, url = "Medi Assist Healthcare Services Limited: Updates", "https://exchange.test/list"
    first, second = filed("XNSE", "Credit Rating"), filed("XNSE", "Resignation")
    bse = filed("XBOM", "BSE Announcements", "544088")
    requests = await job.collect(
        {
            "nse_filings": Records(
                record("nse_filings", "XNSE:1", title, url, first),
                record("nse_filings", "XNSE:2", title, url, second),
            ),
            "bse_filings": Records(record("bse_filings", "XBOM:1", title, url, bse)),
            "rss": Records(record("rss", "story", title, url)),
            # The same story from a second provider joins the publisher's article.
            "gdelt": Records(record("gdelt", "copy", title, url)),
        }
    )
    assert len({request.source_id for request in requests.values()}) == 1
    documents = {run_key: await job.ingest(request) for run_key, request in requests.items()}
    expected = [first, second, bse, None]
    values = [value and value.model_dump(mode="json") for value in expected]
    assert [job.filing(document_id) for document_id in documents.values()] == values
    # One is finished while the others are still being analysed, then all are.
    for run_key, document_id in documents.items():
        job.store.completed(run_key, document_id)
        assert [job.filing(value) for value in documents.values()] == values


async def test_a_submission_that_is_not_the_filings_own_finds_nothing(repository):
    job = Job(repository)
    filing = filed("XBOM", "BSE Announcements", "544088")
    item = record(
        "bse_filings", "XBOM:1", "Medi Assist: Updates", "https://exchange.test/1", filing
    )
    ((run_key, request),) = (await job.collect({"bse_filings": Records(item)})).items()
    other_source = (
        await DirectGateway(repository, Submitted()).request(
            "POST", "/api/v1/sources", {"name": "Other", "kind": "web"}
        )
    )["source_id"]
    own = await job.ingest(request)
    # The filing's key under another source, and another key under the filing's source.
    for changes in ({"source_id": other_source}, {"idempotency_key": "by-hand"}):
        stranger = await job.ingest(request.model_copy(update=changes))
        assert job.filing(stranger) is None
    assert job.filing(own)["scrip_code"] == "544088"
    with repository.sessions() as session:
        assert filing_of(session, "doc_missing") is None
        # Once an article has its document, no other document can claim it by key.
        session.execute(update(ProviderArticleRow).values(document_id=stranger))
        assert filing_of(session, own) is None


async def test_nse_and_bse_copies_join_on_the_exchanges_category(repository):
    """NSE's headline says nothing; only its category makes it the order BSE describes."""
    seed(repository.sessions)
    job = Job(repository)
    company = "Medi Assist Healthcare Services"
    requests = await job.collect(
        {
            "nse_filings": Records(
                record(
                    "nse_filings",
                    "XNSE:1",
                    f"{company} Limited: Updates",
                    "https://exchange.test/nse",
                    filed("XNSE", "Bagging/Receiving of orders/contracts"),
                )
            ),
            "bse_filings": Records(
                record(
                    "bse_filings",
                    "XBOM:1",
                    f"{company} Ltd: Order received from a state insurer",
                    "https://exchange.test/bse",
                    filed("XBOM", "BSE Announcements", "544088"),
                )
            ),
        }
    )
    documents = {run_key: await job.ingest(request) for run_key, request in requests.items()}
    for run_key, document_id in documents.items():
        await job.analyse(document_id, run_key)
    earlier = [
        [row.earlier for row in job.outputs(run_key, "novelty") if row.entity_id]
        for run_key in documents
    ]
    assert earlier == [[0], [1]]
