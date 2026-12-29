"""India event types and novelty against PostgreSQL: what the stages read (N2b)."""
# ruff: noqa: F811 -- pytest imports the disposable-schema fixture by name.

from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from aegis.ingestion.service import IngestionService
from aegis.intelligence.engine import build_engine
from aegis.intelligence.india_events import IndiaEventClassifier
from aegis.intelligence.novelty import NoveltyScorer
from aegis.intelligence.pipeline import AnalysisPipeline, stable_id
from aegis.persistence.models import AnalysisRow, DocumentRow, IngestionRow
from apps.worker.intelligence_activities import IntelligenceActivities
from tests.ingestion.test_pipeline import MemoryStorage, repository  # noqa: F401
from tests.integration.test_entity_linking_db import NOW, document, filing, seed, uid

pytestmark = [
    pytest.mark.integration,
    pytest.mark.database,
    pytest.mark.usefixtures("small_company_list"),
]
RUN = "run-2"


def analysis(session, analysis_id, document_id, kind, outputs, created=NOW):
    session.add(
        AnalysisRow(
            analysis_id=analysis_id,
            document_id=document_id,
            analysis_type=kind,
            provider="local-baseline",
            model_name=kind,
            model_version="1",
            configuration_hash="0" * 64,
            created_at=created,
            available_at=created,
            outputs=outputs,
        )
    )


def test_stages_read_the_filing_this_runs_analyses_and_the_stories_before(repository):
    bhel = uid("ent", 1)
    with repository.sessions.begin() as session:
        seed(session)
        nse = document(
            session,
            11,
            "Bharat Heavy Electricals Limited: Bagging of order",
            "Order from Dangote.",
            filing(venue="XNSE", feed="nse-announcements", category="Bagging/Receiving of orders"),
        )
        bse = document(
            session,
            12,
            "Bharat Heavy Electricals Ltd: Order Receipt from M/s Dangote",
            "Order Receipt",
            filing(scrip_code="500103", company="Bharat Heavy Electricals Ltd"),
        )
        stale = document(session, 13, "Bharat Heavy Electricals wins order", "Old.")
        session.flush()
        # The NSE copy came first; the stale story is older than the 24-hour window.
        for document_id, minutes in ((nse, -30), (bse, 0), (stale, -25 * 60)):
            row = session.get(DocumentRow, document_id)
            row.first_seen_at = NOW + timedelta(minutes=minutes)
        # The NSE copy's latest analyses, as an earlier run stored them.
        link = {"result_type": "entity_link", "entity_id": bhel, "isin": "INE257A01026"}
        analysis(
            session,
            uid("ana", 1),
            nse,
            "entity_link",
            [{**link, "relevance": 100, "basis": "filing", "method": "symbol", "mentions": 0}],
        )
        analysis(
            session,
            uid("ana", 2),
            nse,
            "india_event",
            [
                {
                    "result_type": "india_event",
                    "label": "order_win",
                    "confidence": 0.9,
                    "rule": "exchange_category",
                }
            ],
        )
        analysis(
            session,
            uid("ana", 3),
            nse,
            "novelty",
            [{"result_type": "novelty", "cluster_id": nse, "earlier": 0, "novelty": 100}],
        )
        # This run's link for the BSE copy.
        analysis(
            session,
            stable_id("ana", f"{RUN}:linking"),
            bse,
            "entity_link",
            [{**link, "relevance": 100, "basis": "filing", "method": "scrip_code", "mentions": 0}],
        )
    pipeline = AnalysisPipeline(repository, None, "local")  # type: ignore[arg-type]

    document_value, metadata = pipeline.filing(bse)
    assert metadata is not None and metadata["scrip_code"] == "500103"
    events = IndiaEventClassifier().classify(document_value, metadata)
    assert [row.label for row in events.outputs] == ["order_win"]
    with repository.sessions.begin() as session:
        analysis(
            session,
            stable_id("ana", f"{RUN}:india_events"),
            bse,
            "india_event",
            [row.model_dump(mode="json") for row in events.outputs],
        )

    document_value, current, linked, earlier = pipeline.novelty_context(bse, RUN)
    assert current.labels == {"order_win"} and linked == [bhel]
    assert [story.document_id for story in earlier] == [nse]  # the stale story is outside
    (story,) = earlier
    assert (story.cluster_id, story.relevant, story.labels) == (nse, {bhel}, {"order_win"})

    rows = NoveltyScorer().score(document_value, current, linked, earlier).outputs
    own, entity = rows
    # Different headlines, so not a near-duplicate; but the same order for the same
    # company, so for BHEL it is the second story.
    assert (own.cluster_id, own.duplicate_of, own.novelty) == (bse, None, 100)
    assert (entity.entity_id, entity.earlier, entity.novelty) == (bhel, 1, 50)


@pytest.fixture
def copies(repository):
    """NSE's and BSE's copy of one announcement, ingested NSE first and filed BSE first."""
    with repository.sessions.begin() as session:
        seed(session)
        nse = document(
            session,
            21,
            "Bharat Heavy Electricals Limited: Bagging of order",
            "Order from Dangote.",
            filing(
                venue="XNSE",
                feed="nse-announcements",
                category="Bagging/Receiving of orders",
                company="Bharat Heavy Electricals Limited",
            ),
        )
        bse = document(
            session,
            22,
            "Bharat Heavy Electricals Ltd: Order Receipt from M/s Dangote",
            "Order Receipt",
            filing(scrip_code="500103", company="Bharat Heavy Electricals Ltd"),
        )
        for document_id, provider, seen, filed in (
            (nse, "nse_filings", -10, -100),
            (bse, "bse_filings", -5, -120),
        ):
            row = session.get(DocumentRow, document_id)
            row.first_seen_at = NOW + timedelta(minutes=seen)
            row.published_at = NOW + timedelta(minutes=filed)
            ingestion = session.get(IngestionRow, row.ingestion_id)
            ingestion.idempotency_key = f"live:{provider}:{document_id}"
    worker = IntelligenceActivities(
        IngestionService(repository, MemoryStorage(), "test"),
        build_engine("offline"),
        AnalysisPipeline(repository, None, "local"),  # type: ignore[arg-type]
    )
    return repository, worker, nse, bse


async def stage(worker, document_id, run_key, *tasks):
    for task in tasks:
        done = await worker.analyze(task, document_id, run_key, "test")
        assert done["status"] == "completed", (task, done)


def bhel_novelty(repository, run_key):
    with repository.sessions() as session:
        row = session.get(AnalysisRow, stable_id("ana", f"{run_key}:novelty"))
        assert row.model_version == "2"
        (value,) = (o["novelty"] for o in row.outputs if o["entity_id"] == uid("ent", 1))
        return value


@pytest.mark.parametrize("nse_scored_first", [True, False])
async def test_reverse_ingestion_does_not_decide_which_copy_was_first(copies, nse_scored_first):
    repository, worker, nse, bse = copies
    for document_id in (nse, bse):
        await stage(worker, document_id, f"run-{document_id}", "linking", "india_events")
    for document_id in (nse, bse) if nse_scored_first else (bse, nse):
        await stage(worker, document_id, f"run-{document_id}", "novelty")
    # BSE released it 20 minutes before NSE, though Aegis read NSE's feed first.
    assert bhel_novelty(repository, f"run-{bse}") == 100
    assert bhel_novelty(repository, f"run-{nse}") == 50


async def test_nse_goes_first_when_both_copies_carry_one_time(copies):
    repository, worker, nse, bse = copies
    with repository.sessions.begin() as session:
        for document_id in (nse, bse):
            session.get(DocumentRow, document_id).published_at = NOW - timedelta(hours=2)
    for document_id in (bse, nse):
        await stage(worker, document_id, f"run-{document_id}", "linking", "india_events")
    for document_id in (bse, nse):
        await stage(worker, document_id, f"run-{document_id}", "novelty")
    assert bhel_novelty(repository, f"run-{nse}") == 100
    assert bhel_novelty(repository, f"run-{bse}") == 50


async def test_without_a_trusted_time_first_seen_decides(copies):
    repository, worker, nse, bse = copies
    with repository.sessions.begin() as session:
        # As the collector leaves it for a feed with trust_times off.
        for document_id in (nse, bse):
            session.get(DocumentRow, document_id).published_at = None
    for document_id in (bse, nse):
        await stage(worker, document_id, f"run-{document_id}", "linking", "india_events")
    for document_id in (bse, nse):
        await stage(worker, document_id, f"run-{document_id}", "novelty")
    assert bhel_novelty(repository, f"run-{nse}") == 100
    assert bhel_novelty(repository, f"run-{bse}") == 50


async def test_a_copy_found_after_the_other_was_scored_never_becomes_the_first(copies):
    repository, worker, nse, bse = copies
    await stage(worker, nse, "nse-1", "linking", "india_events", "novelty")
    # BSE's copy was still being analysed, so it was not compared.
    assert bhel_novelty(repository, "nse-1") == 100
    await stage(worker, bse, "bse-1", "linking", "india_events", "novelty")
    # BSE's time is earlier, but Aegis had already given NSE's copy as the first.
    assert bhel_novelty(repository, "bse-1") == 50
    # A later run gives the same answer: it does not use what was learnt since.
    for document_id, first in ((bse, 50), (nse, 100)):
        run_key = f"again-{uuid4().hex}"
        await stage(worker, document_id, run_key, "linking", "india_events", "novelty")
        assert bhel_novelty(repository, run_key) == first
    with repository.sessions() as session:
        kinds = list(session.scalars(select(AnalysisRow.analysis_type)))
    assert kinds.count("novelty") == 4  # every run's score is kept
