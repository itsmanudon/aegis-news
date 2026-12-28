"""NSE session, first open and observed lag of a document (issues #10 and #11)."""

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from aegis.contracts.feed import FeedDocument, FeedItem, FeedItemV2, MarketTiming
from aegis.intelligence.market_time import (
    FULL_WEEKEND_SESSIONS,
    HOLIDAYS,
    IST,
    is_trading_day,
    market_timing,
    next_open,
    session_at,
)
from aegis.providers.feeds import load_feeds, nse_record, parse_items

ROOT = Path(__file__).parents[2]


def ist(month, day, hour=0, minute=0, second=0, year=2026):
    return datetime(year, month, day, hour, minute, second, tzinfo=IST)


@pytest.mark.parametrize(
    ("moment", "session", "opening"),
    [
        # Friday 11 Dec 2026, a normal session; the weekend follows.
        (ist(12, 11, 0, 0), "pre_open", ist(12, 11, 9, 15)),
        (ist(12, 11, 9, 14, 59), "pre_open", ist(12, 11, 9, 15)),
        # At the bell it is too late for that open.
        (ist(12, 11, 9, 15), "regular", ist(12, 14, 9, 15)),
        (ist(12, 11, 15, 29, 59), "regular", ist(12, 14, 9, 15)),
        (ist(12, 11, 15, 30), "post_close", ist(12, 14, 9, 15)),
        (ist(12, 12, 11, 0), "non_trading_day", ist(12, 14, 9, 15)),
        # A weekday close leads to the next morning.
        (ist(12, 14, 18, 0), "post_close", ist(12, 15, 9, 15)),
        # Christmas is a Friday: Thursday evening waits until Monday.
        (ist(12, 24, 16, 0), "post_close", ist(12, 28, 9, 15)),
        (ist(12, 25, 10, 0), "non_trading_day", ist(12, 28, 9, 15)),
        # Budget Sunday, 1 Feb 2026, was a full session.
        (ist(1, 31, 12, 0), "non_trading_day", ist(2, 1, 9, 15)),
        (ist(2, 1, 10, 0), "regular", ist(2, 2, 9, 15)),
        # Diwali Sunday, 8 Nov 2026: the Muhurat hour is not an open to act at. Tuesday
        # 10 Nov is a holiday.
        (ist(11, 8, 18, 30), "non_trading_day", ist(11, 9, 9, 15)),
        (ist(11, 9, 16, 0), "post_close", ist(11, 11, 9, 15)),
    ],
)
def test_session_and_next_open(moment, session, opening):
    for value in (moment, moment.astimezone(UTC)):
        assert session_at(value) == session
        assert next_open(value) == opening


def test_the_day_is_the_indian_one():
    # 21:30 UTC on Thursday, the daily job's hour, is 03:00 on Friday in India.
    moment = datetime(2026, 12, 10, 21, 30, tzinfo=UTC)
    assert session_at(moment) == "pre_open"
    assert next_open(moment) == datetime(2026, 12, 11, 3, 45, tzinfo=UTC)


def test_unknown_years_give_null_not_a_guess():
    assert is_trading_day(date(2025, 6, 2)) is None and is_trading_day(date(2028, 1, 4)) is None
    assert session_at(ist(1, 4, 10, year=2028)) is None
    assert next_open(ist(1, 4, 8, year=2028)) is None
    # The session on the last day of 2027 is known; the open after it is not.
    assert next_open(ist(12, 31, 8, year=2027)) == ist(12, 31, 9, 15, year=2027)
    assert session_at(ist(12, 31, 16, year=2027)) == "post_close"
    assert next_open(ist(12, 31, 16, year=2027)) is None
    # The lag needs no calendar.
    timing = market_timing(ist(1, 1, 10, year=2028), ist(1, 4, 10, year=2028))
    assert (timing.session, timing.tradable_from) == (None, None)
    assert (timing.observed_lag_seconds, timing.stale_on_arrival) == (3 * 86400, True)


def test_the_2027_list_from_nses_circular():
    assert next_open(ist(12, 31, 16)) == ist(1, 1, 9, 15, year=2027)  # New Year's Day trades
    # 14 and 15 April 2027 are both holidays.
    assert next_open(ist(4, 13, 16, year=2027)) == ist(4, 16, 9, 15, year=2027)
    assert session_at(ist(3, 10, 10, year=2027)) == "non_trading_day"
    assert len(HOLIDAYS[2027]) == 10


def test_the_calendar_table_is_consistent():
    for year, days in HOLIDAYS.items():
        assert all(day.year == year and day.weekday() < 5 for day in days)
    assert all(d.weekday() >= 5 and d.year in HOLIDAYS for d in FULL_WEEKEND_SESSIONS)


def test_timing_starts_from_the_later_time():
    published, seen = ist(12, 14, 11), ist(12, 15, 3)
    late = market_timing(published, seen)
    # Out on Monday morning, but Aegis had it on Tuesday before the open.
    assert (late.session, late.tradable_from) == ("pre_open", ist(12, 15, 9, 15))
    assert (late.observed_lag_seconds, late.stale_on_arrival) == (16 * 3600, False)
    # A source time after Aegis saw the item is kept as claimed, and moves the open.
    ahead = market_timing(seen, published)
    assert (ahead.session, ahead.tradable_from) == ("pre_open", ist(12, 15, 9, 15))
    assert (ahead.observed_lag_seconds, ahead.stale_on_arrival) == (-16 * 3600, False)
    # No trusted source time (NSE corporate actions): only when Aegis saw it is known.
    unknown = market_timing(None, published)
    assert (unknown.session, unknown.tradable_from) == ("regular", ist(12, 15, 9, 15))
    assert (unknown.observed_lag_seconds, unknown.stale_on_arrival) == (None, None)


def test_stale_means_above_48_hours():
    published = ist(12, 14, 11)
    assert market_timing(published, published + timedelta(hours=48)).stale_on_arrival is False
    assert market_timing(published, published + timedelta(hours=48, seconds=1)).stale_on_arrival


def test_nse_insider_items_from_may_are_stale_in_december():
    """Issue #11: the feed built on 11 Dec 2026 still lists filings of 2 May."""
    feeds = load_feeds(ROOT / "data/feeds/india.json")
    feed = next(f for f in feeds.feeds if f.id == "nse-insider-trading")
    content = (ROOT / "tests/fixtures/feeds/nse_insider_trading.xml").read_bytes()
    records = [nse_record(feed, item) for item in parse_items(content)]
    seen = ist(12, 11, 14, 50, 37)  # the feed's lastBuildDate
    # The source's claim is kept as it is.
    assert [r.published_at for r in records] == [ist(5, 2, 16, 46), ist(5, 2, 14, 20)]
    for record in records:
        timing = market_timing(record.published_at, seen)
        assert timing.stale_on_arrival is True
        assert timing.observed_lag_seconds == (seen - record.published_at).total_seconds()
        # Not Monday 4 May, the open after the exchange's time.
        assert (timing.session, timing.tradable_from) == ("regular", ist(12, 14, 9, 15))


def test_the_fields_are_optional_and_only_in_v2():
    fields = set(MarketTiming.model_fields)
    assert fields == {"session", "tradable_from", "observed_lag_seconds", "stale_on_arrival"}
    assert not fields & (set(FeedItem.model_fields) | set(FeedDocument.model_fields))
    assert not fields & set(FeedItemV2.model_json_schema()["required"])
    schemas = json.loads((ROOT / "schemas/openapi/v1.json").read_text())["components"]["schemas"]
    assert fields <= set(schemas["FeedItemV2"]["properties"])
    assert fields <= set(schemas["DocumentIntelligenceV2"]["properties"])
    for name in ("FeedItem", "FeedDocument", "DocumentIntelligence"):
        assert not fields & set(schemas[name]["properties"])
