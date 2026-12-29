"""When a listing identified its company, and which mapping a document uses (issue #14).

``valid_from`` is the first day a mapping held and ``valid_to`` the first day it no longer
did. Both are days in the exchange's calendar. **Null means unknown or still open, never
"always"**: a null ``valid_from`` says nobody recorded the start, and a null ``valid_to``
that no end has been seen. docs/instruments.md, "Validity dates", is the reference.
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, and_, or_

from aegis.persistence.models import AssetMappingRow

# Only NSE and BSE listings carry dates so far, and both keep Indian time.
TIMEZONE = "Asia/Kolkata"

# Which mapping to believe when several may hold on a day because a start is unknown: a
# known start first (the latest), then the one known to end soonest. A symbol given up on
# a recorded day belonged to its old holder until then, whoever holds it now.
PREFERENCE = (
    AssetMappingRow.valid_from.desc().nulls_last(),
    AssetMappingRow.valid_to.asc().nulls_last(),
    AssetMappingRow.identifier,
    AssetMappingRow.mapping_id,
)


def exchange_day(moment: datetime) -> date:
    return moment.astimezone(ZoneInfo(TIMEZONE)).date()


def document_day(published_at: datetime | None, first_seen_at: datetime) -> date:
    """The day a document speaks of its companies: when its source says it was published,
    never later than Aegis saw it, and when Aegis saw it if the source gives no time."""
    return exchange_day(min(published_at, first_seen_at) if published_at else first_seen_at)


def covers(mapping: AssetMappingRow, day: date) -> bool:
    return (mapping.valid_from is None or mapping.valid_from <= day) and (
        mapping.valid_to is None or day < mapping.valid_to
    )


def valid_on(day: date) -> ColumnElement[bool]:
    """``covers`` as a SQL condition."""
    return and_(
        or_(AssetMappingRow.valid_from.is_(None), AssetMappingRow.valid_from <= day),
        or_(AssetMappingRow.valid_to.is_(None), AssetMappingRow.valid_to > day),
    )
