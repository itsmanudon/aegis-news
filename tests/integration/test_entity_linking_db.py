"""Entity linking against PostgreSQL: the filing's company and the linking context (N2a)."""
# ruff: noqa: F811 -- pytest imports the disposable-schema fixture by name.

from datetime import UTC, datetime
from uuid import UUID

import pytest

from aegis.intelligence.linking import EntityLinker
from aegis.intelligence.pipeline import AnalysisPipeline, stable_id
from aegis.intelligence.resolution import match_keys
from aegis.intelligence.subjects import filing_subject
from aegis.persistence.models import (
    AnalysisRow,
    AssetMappingRow,
    DocumentRow,
    EntityMentionRow,
    EntityNameRow,
    EntityRow,
    IngestionRow,
    RawObjectRow,
    SourceRow,
)
from aegis.providers.persistence import ProviderArticleRow, ProviderEvidenceRow
from tests.ingestion.test_pipeline import repository  # noqa: F401

pytestmark = [
    pytest.mark.integration,
    pytest.mark.database,
    pytest.mark.usefixtures("small_company_list"),
]
NOW = datetime(2026, 12, 11, 9, 50, tzinfo=UTC)
RUN = "run-1"


def uid(prefix: str, number: int) -> str:
    return f"{prefix}_{UUID(int=number)}"


COMPANIES = {
    # number: (name, aliases, NSE symbol, BSE code, ISIN)
    1: ("Bharat Heavy Electricals Limited", ("BHEL",), "BHEL", "500103", "INE257A01026"),
    2: ("Tata Consultancy Services Limited", ("TCS",), "TCS", "532540", "INE467B01029"),
    3: ("Pfizer Limited", (), "PFIZER", "500680", "INE182A01018"),
    4: ("Pfizer Inc.", (), None, None, None),
    5: ("ICRA Limited", (), "ICRA", "532835", "INE725G01011"),
    6: ("Bharat Petroleum Corporation Limited", (), "BPCL", "500547", "INE029A01011"),
}


def source(session) -> None:
    session.add(
        SourceRow(
            source_id=uid("src", 1),
            name="BSE",
            kind="feed",
            url="https://www.bseindia.com/",
            created_at=NOW,
        )
    )
    session.flush()


def seed(session) -> None:
    for number, (name, aliases, symbol, code, isin) in COMPANIES.items():
        entity_id = uid("ent", number)
        session.add(
            EntityRow(entity_id=entity_id, canonical_name=name, kind="organization", created_at=NOW)
        )
        session.flush()
        keys = {key for value in (name, *aliases) for key in match_keys(value)}
        for key in sorted(keys):
            session.add(EntityNameRow(entity_id=entity_id, key=key, kind="name", created_at=NOW))
        for index, (scheme, venue, identifier) in enumerate(
            (
                ("exchange_symbol", "XNSE", symbol),
                ("exchange_symbol", "XBOM", code),
                ("isin", None, isin),
            )
        ):
            if identifier:
                session.add(
                    AssetMappingRow(
                        mapping_id=uid("map", number * 10 + index),
                        entity_id=entity_id,
                        scheme=scheme,
                        venue=venue,
                        identifier=identifier,
                        created_at=NOW,
                    )
                )
    source(session)


def document(
    session, number: int, title: str, text: str, filing: dict | None = None, key: str = ""
) -> str:
    raw, ingestion, document_id = uid("raw", number), uid("ing", number), uid("doc", number)
    session.add(
        RawObjectRow(
            raw_object_id=raw,
            bucket="test",
            key=str(number),
            sha256="0" * 64,
            size_bytes=0,
            content_type="text/plain",
            created_at=NOW,
        )
    )
    session.flush()
    session.add(
        IngestionRow(
            ingestion_id=ingestion,
            source_id=uid("src", 1),
            raw_object_id=raw,
            source_url=f"https://www.bseindia.com/x/{number}.pdf",
            first_seen_at=NOW,
            ingested_at=NOW,
            idempotency_key=key + str(number),
        )
    )
    session.flush()
    session.add(
        DocumentRow(
            document_id=document_id,
            ingestion_id=ingestion,
            source_id=uid("src", 1),
            title=title,
            text=text,
            language="en",
            first_seen_at=NOW,
            ingested_at=NOW,
            created_at=NOW,
        )
    )
    session.flush()
    if filing is not None:
        article = str(UUID(int=number))
        session.add(
            ProviderArticleRow(
                article_id=article,
                source_id=uid("src", 1),
                document_id=document_id,
                request={},
                title=title,
                acquired_at=NOW,
            )
        )
        session.flush()
        session.add(
            ProviderEvidenceRow(
                evidence_key=f"e{number}",
                article_id=article,
                provider="bse_filings",
                metadata_value={"filing": filing},
                acquired_at=NOW,
            )
        )
        session.flush()
    return document_id


def filing(**values) -> dict:
    return {"venue": "XBOM", "feed": "bse-announcements", "category": None, **values}


def test_the_filing_company_is_found_by_code_then_name_then_symbol(repository):
    with repository.sessions.begin() as session:
        seed(session)
        subject = lambda **values: filing_subject(session, filing(**values))  # noqa: E731
        assert subject(scrip_code="500103", company="Wrong Name Ltd") == (
            subject(scrip_code="500103")
        )
        assert subject(scrip_code="500103").entity_id == uid("ent", 1)
        assert subject(scrip_code="500103").method == "scrip_code"
        found = subject(company="ICRA Limited")
        assert (found.entity_id, found.method) == (uid("ent", 5), "company_name")
        # BSE abbreviates: "Ltd" and the full name share a key.
        assert subject(company="Bharat Heavy Electricals Ltd").entity_id == uid("ent", 1)
        # BSE abbreviates "Corporation"; a debt code is not the equity's code.
        corpn = subject(scrip_code="732557", company="Bharat Petroleum Corpn Ltd")
        assert (corpn.entity_id, corpn.method) == (uid("ent", 6), "company_name")
        # Two companies own "pfizer": the symbol settles it, else no link.
        assert subject(company="Pfizer") is None
        settled = subject(company="Pfizer", symbol="PFIZER")
        assert (settled.entity_id, settled.method) == (uid("ent", 3), "symbol")
        # A symbol alone is used only when the name finds nothing.
        assert subject(company="Unknown Co Ltd", symbol="TCS").entity_id == uid("ent", 2)
        assert subject(company="Unknown Co Ltd") is None
        assert filing_subject(session, None) is None


def test_linking_context_and_link_for_a_filing_and_for_news(repository):
    with repository.sessions.begin() as session:
        seed(session)
        bse = document(
            session,
            1,
            "Bharat Heavy Electricals Ltd: Order Receipt",
            "Order received. TCS is not involved.",
            filing(scrip_code="500103", company="Bharat Heavy Electricals Ltd"),
        )
        news = document(session, 2, "TCS wins a deal", "Analysts said TCS and BHEL rose.")
        # The resolver's body links for the news story: TCS at 14, BHEL at 22.
        extraction = stable_id("ana", f"{RUN}:entities")
        for number, (surface, start) in enumerate((("TCS", 14), ("BHEL", 22)), start=1):
            session.add(
                EntityMentionRow(
                    mention_id=uid("mention", number),
                    document_id=news,
                    surface=surface,
                    start_offset=start,
                    end_offset=start + len(surface),
                    evidence_kind="model_output",
                    analysis_id=extraction,
                )
            )
        session.add(
            AnalysisRow(
                analysis_id=extraction,
                document_id=news,
                analysis_type="entity_extraction",
                provider="local-baseline",
                model_name="name-spans",
                model_version="2",
                configuration_hash="0" * 64,
                created_at=NOW,
                available_at=NOW,
                outputs=[
                    {
                        "result_type": "entity_extraction",
                        "surface": "TCS",
                        "start_offset": 14,
                        "end_offset": 17,
                        "confidence": 0.5,
                    }
                ],
            )
        )
        session.add(
            AnalysisRow(
                analysis_id=stable_id("ana", f"{RUN}:resolution"),
                document_id=news,
                analysis_type="entity_resolution",
                provider="local-baseline",
                model_name="candidate-resolver",
                model_version="4",
                configuration_hash="0" * 64,
                created_at=NOW,
                available_at=NOW,
                outputs=[
                    {
                        "result_type": "entity_resolution",
                        "mention_id": uid("mention", n),
                        "entity_id": uid("ent", e),
                        "confidence": 1.0,
                    }
                    for n, e in ((1, 2), (2, 1))
                ],
            )
        )
    pipeline = AnalysisPipeline(repository, None, "local")  # type: ignore[arg-type]
    linker = EntityLinker()

    context = pipeline.linking_context(bse, RUN)
    assert context.subject is not None and context.subject.method == "scrip_code"
    rows = {
        row.entity_id: row
        for row in linker.link(
            context.document, context.subject, context.headline, context.body, context.isins
        ).outputs
    }
    assert rows[uid("ent", 1)].relevance == 100 and rows[uid("ent", 1)].isin == "INE257A01026"
    # No resolution analysis in this run for the filing: only the subject.
    assert set(rows) == {uid("ent", 1)}

    context = pipeline.linking_context(news, RUN)
    assert context.subject is None
    assert context.headline == [(uid("ent", 2), 0)]
    result = linker.link(
        context.document, context.subject, context.headline, context.body, context.isins
    )
    rows = {row.entity_id: row for row in result.outputs}
    assert (rows[uid("ent", 2)].relevance, rows[uid("ent", 2)].basis) == (100, "headline")
    assert rows[uid("ent", 2)].mentions == 1 and rows[uid("ent", 2)].isin == "INE467B01029"
    assert (rows[uid("ent", 1)].relevance, rows[uid("ent", 1)].basis) == (60, "body")


def test_a_filing_whose_filer_is_unknown_alerts_nobody(repository):
    """Its metadata names an unlisted company, or its metadata was not found at all."""
    title = "Arka Fincap Ltd: ICRA downgrades the rating"
    with repository.sessions.begin() as session:
        seed(session)
        unlisted = filing(scrip_code="999999", company="Arka Fincap Ltd")
        bse = document(session, 1, title, "Rating letter from ICRA.", unlisted)
        lost = document(session, 2, title, "Rating letter from ICRA.", key="live:bse_filings:")
        news = document(session, 3, title, "Rating letter from ICRA.", key="live:newsdata:")
    pipeline = AnalysisPipeline(repository, None, "local")  # type: ignore[arg-type]

    def scores(document_id):
        context = pipeline.linking_context(document_id, RUN)
        assert context.subject is None
        result = EntityLinker().link(
            context.document,
            context.subject,
            context.headline,
            context.body,
            context.isins,
            filing=context.filing,
        )
        return {row.entity_id: row.relevance for row in result.outputs}

    assert scores(bse) == scores(lost) == {uid("ent", 5): 70}
    assert scores(news) == {uid("ent", 5): 100}
