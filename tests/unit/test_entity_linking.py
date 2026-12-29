"""Entity linking to ISIN and relevance (N2a): the rules, without a database."""

from datetime import UTC, datetime

import pytest

from aegis.domain.ids import new_id
from aegis.domain.models import Entity, EntityLinkResult, NewsDocument
from aegis.intelligence.errors import NoPredictions
from aegis.intelligence.linking import (
    BodyMention,
    EntityLinker,
    Subject,
    body_relevance,
    headline_entities,
)
from aegis.intelligence.resolution import Resolver, match_keys

NOW = datetime(2026, 12, 11, 9, 50, tzinfo=UTC)
BHEL, DANGOTE, TCS, INFY = (new_id("ent") for _ in range(4))
ENTITIES = (
    Entity(
        entity_id=BHEL,
        canonical_name="Bharat Heavy Electricals Limited",
        kind="organization",
        created_at=NOW,
    ),
    Entity(
        entity_id=DANGOTE,
        canonical_name="Dangote Projects Limited",
        kind="organization",
        created_at=NOW,
    ),
    Entity(
        entity_id=TCS,
        canonical_name="Tata Consultancy Services Limited",
        kind="organization",
        created_at=NOW,
    ),
    Entity(entity_id=INFY, canonical_name="Infosys Limited", kind="organization", created_at=NOW),
)
NAMES = {
    BHEL: (*match_keys("Bharat Heavy Electricals Limited"), "bhel"),
    DANGOTE: match_keys("Dangote Projects Limited"),
    TCS: (*match_keys("Tata Consultancy Services Limited"), "tcs"),
    INFY: match_keys("Infosys Limited"),
}
ISINS = {BHEL: "INE257A01026", TCS: "INE467B01029", INFY: "INE009A01021"}


def doc(title: str, text: str = "Body text.") -> NewsDocument:
    return NewsDocument(
        document_id=new_id("doc"),
        ingestion_id=new_id("ing"),
        source_id=new_id("src"),
        title=title,
        text=text,
        first_seen_at=NOW,
        ingested_at=NOW,
        created_at=NOW,
    )


def rows(result) -> dict[str, EntityLinkResult]:
    assert result.analysis_type == "entity_link"
    return {row.entity_id: row for row in result.outputs}


def headline(title: str) -> list[tuple[str, int]]:
    return headline_entities(title, ENTITIES, NAMES, Resolver())[0]


def test_headline_scan_takes_the_longest_name_and_keeps_order():
    found = headline("TCS and Infosys lead IT gains as Bharat Heavy Electricals slips")
    assert [entity for entity, _ in found] == [TCS, INFY, BHEL]
    assert headline("Markets close higher on Friday") == []
    # A short name matches only as written: "tcs" in lower case is not the company.
    assert headline("tcs rises") == []


def test_a_filing_is_about_its_company_and_others_in_the_headline_score_70():
    title = "Bharat Heavy Electricals Ltd: Order Receipt from M/s Dangote Projects Limited"
    result = EntityLinker().link(
        doc(title), Subject(BHEL, "scrip_code"), headline(title), [], ISINS
    )
    found = rows(result)
    assert (found[BHEL].relevance, found[BHEL].basis, found[BHEL].method) == (
        100,
        "filing",
        "scrip_code",
    )
    assert found[BHEL].isin == "INE257A01026"
    assert (found[DANGOTE].relevance, found[DANGOTE].basis) == (70, "headline")
    # Not listed in India: linked, but no ISIN.
    assert found[DANGOTE].isin is None
    assert [row.entity_id for row in result.outputs] == [BHEL, DANGOTE]


def test_headline_relevance_sole_first_and_other():
    sole = rows(
        EntityLinker().link(
            doc("Infosys wins a deal"), None, headline("Infosys wins a deal"), [], ISINS
        )
    )
    assert sole[INFY].relevance == 100
    title = "TCS beats Infosys in quarterly growth"
    pair = rows(EntityLinker().link(doc(title), None, headline(title), [], ISINS))
    assert (pair[TCS].relevance, pair[INFY].relevance) == (90, 80)


def test_body_only_entities_stay_below_75():
    text = "Analysts said TCS was strong. " + "x" * 400 + " Later, Infosys and Infosys again."
    body = [BodyMention(TCS, 14), BodyMention(INFY, 438), BodyMention(INFY, 450)]
    found = rows(EntityLinker().link(doc("Sector wrap", text), None, [], body, ISINS))
    assert (found[TCS].relevance, found[TCS].basis, found[TCS].mentions) == (60, "body", 1)
    assert (found[INFY].relevance, found[INFY].mentions) == (45, 2)
    assert body_relevance([1] * 10) == 70
    assert max(row.relevance for row in found.values()) < 75


def test_an_entity_in_headline_and_body_keeps_its_headline_score_and_counts_body_mentions():
    title = "Infosys raises guidance"
    found = rows(
        EntityLinker().link(
            doc(title), None, headline(title), [BodyMention(INFY, 0), BodyMention(INFY, 30)], ISINS
        )
    )
    assert (found[INFY].relevance, found[INFY].basis, found[INFY].mentions) == (100, "headline", 2)


def test_a_document_about_nothing_known_yields_no_analysis():
    with pytest.raises(NoPredictions):
        EntityLinker().link(doc("Monsoon arrives early"), None, [], [], {})


def test_link_rows_validate_isin_and_relevance():
    with pytest.raises(ValueError):
        EntityLinkResult(
            entity_id=BHEL,
            isin="not-an-isin",
            relevance=50,
            basis="body",
            method="resolution",
            mentions=1,
        )
    with pytest.raises(ValueError):
        EntityLinkResult(
            entity_id=BHEL, relevance=101, basis="body", method="resolution", mentions=1
        )
