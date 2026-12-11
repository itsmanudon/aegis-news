"""India event types and novelty against PostgreSQL: what the stages read (N2b)."""
# ruff: noqa: F811 -- pytest imports the disposable-schema fixture by name.

from datetime import timedelta

import pytest

from aegis.intelligence.india_events import IndiaEventClassifier
from aegis.intelligence.novelty import NoveltyScorer
from aegis.intelligence.pipeline import AnalysisPipeline, stable_id
from aegis.persistence.models import AnalysisRow, DocumentRow
from tests.ingestion.test_pipeline import repository  # noqa: F401
from tests.integration.test_entity_linking_db import NOW, document, filing, seed, uid

pytestmark = [pytest.mark.integration, pytest.mark.database]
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
