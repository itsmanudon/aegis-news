"""When an Indian filing or story could first be acted on at NSE (issues #10 and #11).

Computed when the feed is read, from two stored times: ``published_at``, the source's own
claim, and ``first_seen_at``, when Aegis recorded the item. Everything here starts from
the later of the two (``known_at``), so an item is never placed before Aegis had it, nor
before the source says it was out. docs/feed.md, "Market timing", is the reference.

BSE items use NSE's hours and holidays: the two exchanges publish one holiday list.
"""

from collections.abc import Mapping
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy import select, true
from sqlalchemy.orm import Session

from aegis.contracts.feed import MarketTiming
from aegis.persistence.models import AssetMappingRow
from aegis.providers.persistence import ProviderArticleRow, ProviderEvidenceRow

IST = ZoneInfo("Asia/Kolkata")
OPEN, CLOSE = time(9, 15), time(15, 30)
STALE_AFTER = timedelta(hours=48)
VENUES = ("XNSE", "XBOM")

# Weekday holidays of NSE's and BSE's equity segment, by year. A year is listed only when
# the exchanges' own list for it is known; dates in any other year give null, never a
# guess. Add a year when the exchanges publish it (usually November or December), and any
# holiday they announce during a year.
HOLIDAYS: dict[int, frozenset[date]] = {
    # From StockViz's maintained table (services/markets/india_holidays.py at 0fe06d30),
    # checked there on 25 Nov 2026 against Zerodha's holiday calendar.
    2026: frozenset(
        {
            date(2026, 1, 15),  # Municipal corporation elections in Maharashtra
            date(2026, 1, 26),  # Republic Day
            date(2026, 3, 3),  # Holi
            date(2026, 3, 26),  # Shri Ram Navami
            date(2026, 3, 31),  # Shri Mahavir Jayanti
            date(2026, 4, 3),  # Good Friday
            date(2026, 4, 14),  # Dr. Baba Saheb Ambedkar Jayanti
            date(2026, 5, 1),  # Maharashtra Day
            date(2026, 5, 28),  # Bakri Eid
            date(2026, 6, 26),  # Moharram
            date(2026, 9, 14),  # Ganesh Chaturthi
            date(2026, 10, 2),  # Mahatma Gandhi Jayanti
            date(2026, 10, 20),  # Dussehra
            date(2026, 11, 10),  # Diwali Balipratipada
            date(2026, 11, 24),  # Prakash Gurpurb Sri Guru Nanak Dev
            date(2026, 12, 25),  # Christmas
        }
    ),
    # NSE circular CMTR78111 of 22 Dec 2026. A one-hour Muhurat session is due on 29 Oct.
    2027: frozenset(
        {
            date(2027, 1, 26),  # Republic Day
            date(2027, 3, 10),  # Id-Ul-Fitr
            date(2027, 3, 22),  # Holi
            date(2027, 3, 26),  # Good Friday
            date(2027, 4, 14),  # Dr. Baba Saheb Ambedkar Jayanti
            date(2027, 4, 15),  # Shri Ram Navami
            date(2027, 4, 19),  # Shri Mahavir Jayanti
            date(2027, 5, 17),  # Bakri Eid
            date(2027, 6, 16),  # Moharram
            date(2027, 10, 29),  # Diwali Laxmi Pujan
        }
    ),
}

# Weekend days that traded the full 09:15 to 15:30 session. They count as trading days.
# Short special sessions do not: Diwali Muhurat (one hour, 8 Nov in 2026) and Saturday
# disaster-recovery drills are no ordinary open to act at, so those days stay
# ``non_trading_day`` and ``tradable_from`` passes over them.
FULL_WEEKEND_SESSIONS = frozenset({date(2026, 2, 1)})  # Union Budget


def is_trading_day(day: date) -> bool | None:
    """Whether NSE holds a full session on ``day``; None when the year's list is unknown."""
    holidays = HOLIDAYS.get(day.year)
    if holidays is None:
        return None
    return day in FULL_WEEKEND_SESSIONS or (day.weekday() < 5 and day not in holidays)


def session_at(
    moment: datetime,
) -> Literal["pre_open", "regular", "post_close", "non_trading_day"] | None:
    local = moment.astimezone(IST)
    trading = is_trading_day(local.date())
    if trading is None:
        return None
    if not trading:
        return "non_trading_day"
    if local.time() < OPEN:
        return "pre_open"
    return "regular" if local.time() < CLOSE else "post_close"


def next_open(moment: datetime) -> datetime | None:
    """The first 09:15 IST open strictly after ``moment``. None when finding it would need
    a year whose holidays are unknown."""
    day = moment.astimezone(IST).date()
    while (trading := is_trading_day(day)) is not None:
        opening = datetime.combine(day, OPEN, IST)
        if trading and opening > moment:
            return opening.astimezone(UTC)
        day += timedelta(days=1)
    return None


def market_timing(published_at: datetime | None, first_seen_at: datetime) -> MarketTiming:
    known_at = max(published_at, first_seen_at) if published_at else first_seen_at
    lag = first_seen_at - published_at if published_at else None
    return MarketTiming(
        session=session_at(known_at),
        tradable_from=next_open(known_at),
        observed_lag_seconds=int(lag.total_seconds()) if lag is not None else None,
        stale_on_arrival=lag > STALE_AFTER if lag is not None else None,
    )


def india_linked(
    session: Session, entities: Mapping[str, set[str]], bound: datetime | None
) -> set[str]:
    """The documents linked to NSE or BSE: a filing from either exchange, or one with an
    entity listed on either. ``entities`` holds each document's resolved and linked
    entities; ``bound`` leaves out listings added after it."""
    filings = session.scalars(
        select(ProviderArticleRow.document_id)
        .join(ProviderEvidenceRow, ProviderEvidenceRow.article_id == ProviderArticleRow.article_id)
        .where(
            ProviderArticleRow.document_id.in_(entities),
            ProviderEvidenceRow.metadata_value[("filing", "venue")].as_string().in_(VENUES),
        )
    )
    listed = set(
        session.scalars(
            select(AssetMappingRow.entity_id).where(
                AssetMappingRow.entity_id.in_(set().union(*entities.values())),
                AssetMappingRow.venue.in_(VENUES),
                AssetMappingRow.created_at <= bound if bound else true(),
            )
        )
    )
    return {document for document in filings if document} | {
        document for document, linked in entities.items() if linked & listed
    }
