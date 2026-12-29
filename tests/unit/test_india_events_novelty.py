"""India event taxonomy v2 and novelty (N2b): the rules, without a database."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from aegis.domain.ids import new_id
from aegis.domain.models import NewsDocument, NoveltyResult
from aegis.intelligence.india_events import IndiaEventClassifier, classify
from aegis.intelligence.novelty import NoveltyScorer, Story, before, jaccard, score, tokens

T0 = datetime(2026, 12, 11, 9, 0, tzinfo=UTC)
ROOT = f"doc_{UUID(int=99)}"


def labels(title, text="", filing=None):
    return [row[0] for row in classify(title, text, filing)]


@pytest.mark.parametrize(
    ("feed", "category", "label", "rule"),
    [
        ("nse-financial-results", "Financial Results", "results", "exchange_feed"),
        ("nse-board-meetings", "Board Meeting", "board_meeting", "exchange_feed"),
        ("nse-insider-trading", "Insider Trading", "insider_trade", "exchange_feed"),
        ("nse-announcements", "Credit Rating", "rating_change", "exchange_category"),
        ("nse-announcements", "Analyst/Investor Meet Para A-XBRL", "routine", "exchange_category"),
        ("nse-announcements", "Record Date Updates", "routine", "exchange_category"),
        ("nse-announcements", "Security Cover Certificate", "routine", "exchange_category"),
        ("nse-announcements", "Financial Result Updates", "results", "exchange_category"),
        (
            "nse-announcements",
            "Actions initiated/taken or orders passed-XBRL",
            "regulatory_action",
            "exchange_category",
        ),
        (
            "nse-corporate-actions",
            "INTERIM DIVIDEND - RS 1.25 PER SHARE",
            "dividend",
            "exchange_category",
        ),
        ("nse-corporate-actions", "BONUS 1:1", "bonus_split", "exchange_category"),
    ],
)
def test_exchange_labels_come_first(feed, category, label, rule):
    rows = classify("Some Company Limited: anything", "", {"feed": feed, "category": category})
    assert [(row[0], row[2], row[3]) for row in rows] == [(label, rule, category)]


def test_generic_categories_and_news_fall_back_to_keywords():
    bse = {"feed": "bse-announcements", "category": "BSE Announcements"}
    assert labels("Bharat Heavy Electricals Ltd: Order Receipt from M/s Dangote", "", bse) == [
        "order_win"
    ]
    general = {"feed": "nse-announcements", "category": "General Updates"}
    assert labels("X Limited: Allotment of NCDs", "", general) == ["fund_raise"]
    assert labels("Atomberg raises ₹596.41 crore from 38 anchor investors") == ["fund_raise"]
    # Guidance, not a fund raise: an amount is needed.
    assert labels("Infosys raises guidance") == ["guidance"]
    assert labels("Patel Engineering emerges as lowest bidder for ₹4,534 crore project") == [
        "order_win"
    ]
    assert labels("Goldman Sachs lap up Meesho shares via block deals") == ["bulk_block_deal"]
    assert labels("SEBI penalty on X") == ["regulatory_action"]
    assert labels("Promoter pledge rises at Y") == ["pledge"]
    # Several rules can match; routine is dropped when anything else does.
    assert labels("Outcome of Board Meeting: appointment of a new CFO, intimation") == [
        "management_change",
        "board_meeting",
    ]
    assert labels("Nifty ends higher") == ["other"]


def test_classifier_envelope_keeps_rule_and_category():
    document = doc("ICRA Limited: Schedule of meet")
    result = IndiaEventClassifier().classify(
        document, {"feed": "nse-announcements", "category": "Analyst/Investor Meet"}
    )
    assert result.analysis_type == "india_event" and result.model_version == "1"
    (row,) = result.outputs
    assert (row.label, row.rule, row.category, row.confidence) == (
        "routine",
        "exchange_category",
        "Analyst/Investor Meet",
        0.9,
    )


def doc(title):
    return NewsDocument(
        document_id=new_id("doc"),
        ingestion_id=new_id("ing"),
        source_id=new_id("src"),
        title=title,
        text="Body.",
        first_seen_at=T0,
        ingested_at=T0,
        created_at=T0,
    )


def story(number, minutes, title, cluster=None, relevant=(), labels=(), **times):
    """``times`` (filed_at, ready_at, scored_at) are minutes from T0, like ``minutes``."""
    venue = times.pop("venue", None)
    return Story(
        f"doc_{UUID(int=number)}",
        T0 + timedelta(minutes=minutes),
        title,
        cluster,
        frozenset(relevant),
        frozenset(labels),
        venue,
        **{name: T0 + timedelta(minutes=value) for name, value in times.items()},
    )


def test_headline_tokens_drop_small_words_numbers_and_legal_forms():
    assert tokens("ICRA Ltd: Schedule of the meet on 12 Dec") == {"icra", "schedule", "meet", "dec"}
    assert jaccard(frozenset(), frozenset({"a"})) == 0.0


def test_first_story_is_novel_and_a_near_duplicate_joins_its_cluster():
    first = story(1, 0, "Swiggy extends rally, zooms 12% on huge volume")
    (row,) = score(first, [], [])
    assert (row.cluster_id, row.duplicate_of, row.earlier, row.novelty) == (
        first.document_id,
        None,
        0,
        100,
    )
    second = story(2, 30, "Swiggy extends rally, zooms 12% on heavy volume")
    third = story(3, 60, "Swiggy zooms 12% as rally extends on huge volume")
    (row,) = score(third, [], [first, second])
    assert row.duplicate_of == first.document_id and row.cluster_id == first.document_id
    assert (row.earlier, row.novelty) == (2, 25)
    assert row.similarity is not None and row.similarity >= 0.6


def test_only_the_24_hours_before_count_never_later_stories():
    current = story(5, 24 * 60 + 1, "Swiggy extends rally, zooms 12% on huge volume")
    old = story(1, 0, "Swiggy extends rally, zooms 12% on huge volume")
    later = story(9, 24 * 60 + 2, "Swiggy extends rally, zooms 12% on huge volume")
    (row,) = score(current, [], [old, later])
    assert (row.earlier, row.novelty, row.duplicate_of) == (0, 100, None)


def test_entity_novelty_joins_nse_and_bse_copies_of_one_announcement():
    entity = f"ent_{UUID(int=7)}"
    nse = story(1, 0, "ICRA Limited: Schedule of meet", relevant=[entity], labels=["order_win"])
    bse = story(2, 5, "ICRA Ltd: Receipt of an order from a client", labels=["order_win"])
    other_id = f"ent_{UUID(int=8)}"
    rows = score(bse, [entity, other_id], [nse])
    document, icra, other = rows
    assert document.entity_id is None and document.novelty == 100  # headlines differ
    assert (icra.entity_id, icra.earlier, icra.novelty) == (entity, 1, 50)
    assert (other.entity_id, other.novelty) == (other_id, 100)
    # Routine filings never make each other old news.
    routine = story(3, 10, "ICRA Ltd: Trading window", labels=["routine"])
    earlier = story(4, 1, "ICRA: Newspaper publication", relevant=[entity], labels=["routine"])
    assert score(routine, [entity], [earlier])[1].novelty == 100


def test_a_later_story_inherits_the_cluster_name_of_the_story_it_repeats():
    first = story(1, 0, "Swiggy extends rally zooms on huge volume", cluster=ROOT)
    (row,) = score(story(2, 5, "Swiggy extends rally zooms on huge volume"), [], [first])
    assert row.cluster_id == ROOT


def test_scorer_envelope():
    document = doc("Swiggy extends rally")
    current = Story(document.document_id, T0, document.title)
    a, b = f"ent_{UUID(int=1)}", f"ent_{UUID(int=2)}"
    result = NoveltyScorer().score(document, current, [b, a, a], [])
    assert result.analysis_type == "novelty"
    assert [row.entity_id for row in result.outputs] == [None, a, b]
    with pytest.raises(ValueError):
        NoveltyResult(cluster_id=document.document_id, earlier=0, novelty=101)


def test_templated_filings_of_different_companies_are_not_one_story():
    milk, patanjali = f"ent_{UUID(int=21)}", f"ent_{UUID(int=22)}"
    first = story(
        1,
        0,
        "Patanjali Foods Limited: INTERIM DIVIDEND - RS 1.25 PER SHARE",
        relevant=[patanjali],
        labels=["dividend"],
    )
    second = story(
        2,
        1,
        "Milkfood Limited: INTERIM DIVIDEND - RS 1.25 PER SHARE",
        relevant=[milk],
        labels=["dividend"],
    )
    own, entity = score(second, [milk], [first])
    assert (own.duplicate_of, own.novelty, entity.novelty) == (None, 100, 100)
    # The same company's copy on the other exchange is one story.
    again = story(
        3,
        2,
        "Patanjali Foods Ltd: INTERIM DIVIDEND - RS 1.25 PER SHARE",
        relevant=[patanjali],
        labels=["dividend"],
    )
    own, entity = score(again, [patanjali], [first, second])
    assert (own.duplicate_of, own.novelty, entity.novelty) == (first.document_id, 50, 50)


HEADLINE = "Bharat Heavy Electricals Limited: Bagging of order"


def firsts(*stories):
    """Each story's document novelty when scored against all the others."""
    return [score(s, [], [o for o in stories if o is not s])[0].novelty for s in stories]


def test_filings_of_one_poll_are_ordered_by_the_exchanges_time():
    # Read NSE first, but BSE released its copy 20 minutes earlier.
    nse = story(1, 0, HEADLINE, venue="XNSE", filed_at=-40)
    bse = story(2, 5, HEADLINE, venue="XBOM", filed_at=-60)
    assert firsts(nse, bse) == [50, 100]
    (row,) = score(nse, [], [bse])
    assert row.duplicate_of == row.cluster_id == bse.document_id
    # Without a trusted time, a filing stands where Aegis saw it.
    assert firsts(nse, story(2, 5, HEADLINE, venue="XBOM")) == [100, 50]
    # News never moves ahead of a filing it follows by reading its feed first.
    news = story(3, -2, HEADLINE)
    assert firsts(news, nse, bse) == [25, 50, 100]


def test_a_tie_goes_to_nse_whatever_the_ids_and_the_order_read():
    for nse_id, bse_id, seen in ((1, 2, 0), (2, 1, 0), (2, 1, 5)):
        nse = story(nse_id, seen, HEADLINE, venue="XNSE", filed_at=-40)
        bse = story(bse_id, 1, HEADLINE, venue="XBOM", filed_at=-40)
        assert firsts(nse, bse) == [100, 50]


def test_an_exchange_time_after_aegis_saw_the_item_is_not_believed():
    ahead = story(1, 0, HEADLINE, venue="XBOM", filed_at=30)
    assert ahead.at == ahead.first_seen_at
    assert firsts(ahead, story(2, 10, HEADLINE, venue="XNSE", filed_at=10)) == [100, 50]


def test_a_story_aegis_had_already_scored_stays_ahead_of_an_earlier_filing_found_later():
    had = story(1, 0, HEADLINE, venue="XNSE", filed_at=-60, ready_at=1, scored_at=2)
    late = story(2, 600, HEADLINE, venue="XBOM", filed_at=-120, ready_at=601)
    assert before(had, late) and not before(late, had)
    assert firsts(had, late) == [100, 50]
    # The same after both are scored, so a second run repeats the first.
    late = story(2, 600, HEADLINE, venue="XBOM", filed_at=-120, ready_at=601, scored_at=602)
    assert firsts(had, late) == [100, 50]
    # Both ready before either was scored: the exchange decides.
    late = story(2, 600, HEADLINE, venue="XBOM", filed_at=-120, ready_at=1.5, scored_at=3)
    assert firsts(had, late) == [50, 100]


def test_the_window_is_24_hours_of_the_times_used():
    # Seen in one poll, but released months apart: not one news cycle.
    old = story(1, 0, HEADLINE, venue="XNSE", filed_at=-200 * 24 * 60)
    new = story(2, 1, HEADLINE, venue="XNSE", filed_at=-60)
    assert firsts(old, new) == [100, 100]
