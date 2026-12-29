"""Curated entities with their match keys and instrument listings.

This is the write path for entities and asset mappings. It is a command, not a route:
the list changes rarely, and a route would be one more surface to secure.
"""

import re
from datetime import date, datetime
from typing import Literal, Self
from uuid import NAMESPACE_URL, uuid5

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from aegis.domain.models import NonEmpty
from aegis.intelligence.resolution import match_keys, normalized_name
from aegis.persistence.models import AssetMappingRow, EntityNameRow, EntityRow

# ISO 10383 operating MICs for the markets StockViz trades. Four letters alone is not
# enough: "NYSE" and "NASD" have the shape of a MIC and are not one. Add a code here,
# checked against the ISO 10383 list, when a new venue is needed.
MICS = frozenset(
    {
        "XNAS",  # Nasdaq
        "XNYS",  # New York Stock Exchange
        "XASE",  # NYSE American
        "ARCX",  # NYSE Arca
        "BATS",  # Cboe BZX
        "XNSE",  # National Stock Exchange of India
        "XBOM",  # BSE
        "XLON",  # London Stock Exchange
        "XETR",  # Xetra (Deutsche Börse)
        "XJPX",  # Japan Exchange Group, which operates the Tokyo Stock Exchange
        "XTSE",  # Toronto Stock Exchange
    }
)
ISIN = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")


class Listing(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    scheme: Literal["exchange_symbol", "isin", "provider_id"] = "exchange_symbol"
    identifier: NonEmpty
    venue: NonEmpty | None = None
    # Days in the exchange's calendar, from an exchange file only. Leave them out when the
    # file does not say: an unknown start stays unknown (docs/instruments.md).
    valid_from: date | None = None
    valid_to: date | None = None

    @model_validator(mode="after")
    def check_vocabulary(self) -> Self:
        if self.identifier != self.identifier.strip():
            raise ValueError("identifier must not have surrounding whitespace")
        if self.scheme == "exchange_symbol" and self.venue not in MICS:
            raise ValueError(
                "an exchange symbol needs a venue from the MIC allow-list: "
                + ", ".join(sorted(MICS))
            )
        if self.scheme == "isin" and not (ISIN.fullmatch(self.identifier) and self.venue is None):
            raise ValueError("an ISIN is twelve characters and has no venue")
        if self.valid_from and self.valid_to and self.valid_from >= self.valid_to:
            raise ValueError("valid_from must precede valid_to")
        return self


class InstrumentSeed(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    name: NonEmpty
    kind: Literal["organization", "person", "location", "other"] = "organization"
    aliases: tuple[NonEmpty, ...] = ()
    listings: tuple[Listing, ...] = ()

    @model_validator(mode="after")
    def check_name(self) -> Self:
        if not normalized_name(self.name):
            raise ValueError("name must contain letters or digits")
        return self


class SeedReport(BaseModel):
    model_config = ConfigDict(frozen=True)
    entities_created: int = 0
    entities_existing: int = 0
    names_added: int = 0
    mappings_created: int = 0
    mappings_existing: int = 0
    # Keys that now lead to more than one entity. A mention that matches such a key is
    # left unresolved, so each one is a name worth disambiguating with an alias.
    shared_keys: tuple[str, ...] = Field(default=())
    # Listings the file gives to one entity that already belong to another. Each was
    # skipped; a listing maps to one entity only.
    listing_conflicts: tuple[str, ...] = Field(default=())
    # Open listings stored for an entity in the file that the file no longer lists, and
    # that this run left open.
    listings_not_in_file: tuple[str, ...] = Field(default=())
    # Stored listings that gained an end date: on the exchange's own date when the file
    # gives one, else on the list date.
    mappings_closed: tuple[str, ...] = Field(default=())
    # Closed listings that a newer complete list holds again: each is a new period.
    mappings_reopened: tuple[str, ...] = Field(default=())
    # Stored listings that gained or corrected a date without closing.
    mappings_dated: int = 0
    # Listings in the file that are closed here. Only a complete list reopens one.
    listings_closed_here: tuple[str, ...] = Field(default=())


def describe(scheme: str, identifier: str, venue: str | None) -> str:
    return f"{scheme}:{identifier}@{venue}" if venue else f"{scheme}:{identifier}"


def stable(prefix: str, identity: str) -> str:
    return f"{prefix}_{uuid5(NAMESPACE_URL, identity)}"


def find_entity(session: Session, seed: InstrumentSeed) -> EntityRow | None:
    """The entity that already holds this seed's ISIN, else one registered under this
    name's key, else one stored with this exact name.

    The ISIN comes first because a company that changes its name keeps its ISIN: the
    exchanges' files can carry the old and the new name on different days, and matching
    by name alone would start a second, empty entity whose listings all conflict.
    """
    isins = [x.identifier for x in seed.listings if x.scheme == "isin"]
    if isins:
        owner = session.scalar(
            select(AssetMappingRow.entity_id)
            .where(AssetMappingRow.scheme == "isin", AssetMappingRow.identifier.in_(isins))
            .order_by(AssetMappingRow.entity_id)
            .limit(1)
        )
        if owner:
            return session.get(EntityRow, owner)
    full = normalized_name(seed.name)
    entity_id = session.scalar(
        select(EntityNameRow.entity_id)
        .where(EntityNameRow.key == full, EntityNameRow.kind == "name")
        .order_by(EntityNameRow.entity_id)
        .limit(1)
    )
    if entity_id:
        return session.get(EntityRow, entity_id)
    return session.scalar(
        select(EntityRow)
        .where(EntityRow.canonical_name == seed.name)
        .order_by(EntityRow.entity_id)
        .limit(1)
    )


class ListRefused(ValueError):
    """The complete list cannot be applied; nothing was written."""


# What a complete Indian company list speaks for: a listing outside this is never closed.
INDIAN_VENUES = ("XNSE", "XBOM")
CLOSE_LIMIT = 100

Key = tuple[str, str, str | None]


def key_of(listing: Listing | AssetMappingRow) -> Key:
    return listing.scheme, listing.identifier, listing.venue


def overlap(row: AssetMappingRow, listing: Listing) -> bool:
    """Whether both can describe one period; an unknown or open end never rules it out."""
    return not (
        (row.valid_to and listing.valid_from and row.valid_to <= listing.valid_from)
        or (listing.valid_to and row.valid_from and listing.valid_to <= row.valid_from)
    )


def upsert_entity(
    session: Session,
    seed: InstrumentSeed,
    known: EntityRow | None,
    now: datetime,
    counts: dict[str, int],
    touched: set[str],
) -> EntityRow:
    entity = known or find_entity(session, seed)
    if entity is None:
        entity = EntityRow(
            entity_id=stable("ent", "instrument:" + normalized_name(seed.name)),
            canonical_name=seed.name,
            kind=seed.kind,
            created_at=now,
        )
        session.add(entity)
        session.flush()
        counts["entities_created"] += 1
    else:
        counts["entities_existing"] += 1
    # Under another name (found by ISIN after a rename) the seed's name is an alias.
    own = normalized_name(seed.name) == normalized_name(entity.canonical_name)
    names = [(key, "name" if own else "alias") for key in match_keys(seed.name)]
    names += [(key, "alias") for alias in seed.aliases for key in match_keys(alias)]
    for key, kind in names:
        touched.add(key)
        if session.get(EntityNameRow, (entity.entity_id, key)) is None:
            session.add(
                EntityNameRow(entity_id=entity.entity_id, key=key, kind=kind, created_at=now)
            )
            session.flush()
            counts["names_added"] += 1
    return entity


def close_missing(
    session: Session,
    held: set[tuple[str, Key]],
    ended: dict[tuple[str, Key], list[Listing]],
    on: date,
    limit: int,
) -> list[str]:
    """Close every open Indian listing the complete list of ``on`` no longer gives its
    entity. The list shows only that the listing had gone by ``on``, so that is its end.
    ``ended`` holds listings the file itself ends on an exact date: register closes those.
    """
    latest = session.scalar(
        select(
            func.greatest(func.max(AssetMappingRow.valid_from), func.max(AssetMappingRow.valid_to))
        )
    )
    if latest and latest > on:
        raise ListRefused(
            f"the list is of {on}, but dates up to {latest} are stored already; "
            "apply complete lists oldest first"
        )
    missing = [
        row
        for row in session.scalars(
            select(AssetMappingRow)
            .where(
                AssetMappingRow.valid_to.is_(None),
                or_(
                    AssetMappingRow.venue.in_(INDIAN_VENUES),
                    and_(AssetMappingRow.scheme == "isin", AssetMappingRow.identifier.like("IN%")),
                ),
                or_(AssetMappingRow.valid_from.is_(None), AssetMappingRow.valid_from < on),
            )
            .order_by(AssetMappingRow.scheme, AssetMappingRow.identifier, AssetMappingRow.venue)
        )
        if (row.entity_id, key_of(row)) not in held
        and not any(overlap(row, x) for x in ended.get((row.entity_id, key_of(row)), ()))
    ]
    if len(missing) > limit:
        raise ListRefused(
            f"{len(missing)} listings would be closed, more than {limit}: check that the list "
            "holds NSE's main board, its SME board and BSE, or raise the limit"
        )
    for row in missing:
        row.valid_to = on
    session.flush()
    return [describe(*key_of(row)) for row in missing]


def register(
    session: Session,
    seeds: list[InstrumentSeed],
    now: datetime,
    complete_on: date | None = None,
    close_limit: int = CLOSE_LIMIT,
) -> SeedReport:
    """Upsert entities, name keys and mappings. Running it again changes nothing.

    Nothing is ever deleted. With ``complete_on`` the seeds are the whole Indian company
    list as of that day: an open listing it no longer holds is closed, and a closed one it
    holds again gets a new period starting that day.
    """
    counts = dict.fromkeys(
        (
            "entities_created",
            "entities_existing",
            "names_added",
            "mappings_created",
            "mappings_existing",
            "mappings_dated",
        ),
        0,
    )
    touched: set[str] = set()
    conflicts: list[str] = []
    stale: list[str] = []
    closed: list[str] = []
    reopened: list[str] = []
    closed_here: list[str] = []
    by_isin: dict[str, EntityRow] = {}  # within the file: its mappings are written later
    work: list[tuple[InstrumentSeed, EntityRow, Listing]] = []
    entities: dict[str, InstrumentSeed] = {}  # each under the first seed that named it
    for seed in seeds:
        isins = [x.identifier for x in seed.listings if x.scheme == "isin"]
        known = next((by_isin[isin] for isin in isins if isin in by_isin), None)
        entity = upsert_entity(session, seed, known, now, counts, touched)
        by_isin.update(dict.fromkeys(isins, entity))
        entities.setdefault(entity.entity_id, seed)
        work += [(seed, entity, listing) for listing in seed.listings]
    held: set[tuple[str, Key]] = set()
    ended: dict[tuple[str, Key], list[Listing]] = {}
    for _, entity, listing in work:
        if listing.valid_to is None:
            held.add((entity.entity_id, key_of(listing)))
        else:
            ended.setdefault((entity.entity_id, key_of(listing)), []).append(listing)
    if complete_on:
        # Before anything opens: a symbol may have passed to another company in the list.
        closed += close_missing(session, held, ended, complete_on, close_limit)
    # Ended periods first, so an exact end date frees a symbol for its next holder.
    work.sort(key=lambda item: item[2].valid_to is None)
    claimed: set[str] = set()
    for seed, entity, listing in work:
        key = key_of(listing)
        label = describe(*key)
        rows = session.scalars(
            select(AssetMappingRow)
            .where(
                AssetMappingRow.scheme == listing.scheme,
                AssetMappingRow.identifier == listing.identifier,
                AssetMappingRow.venue.is_not_distinct_from(listing.venue),
            )
            .order_by(AssetMappingRow.valid_to.asc().nulls_last(), AssetMappingRow.mapping_id)
        ).all()
        own = [row for row in rows if row.entity_id == entity.entity_id]
        start = listing.valid_from
        if listing.valid_to is None:
            match = next((row for row in own if row.valid_to is None), None)
            last = own[-1].valid_to if own and match is None else None
            if last and not (start and start >= last):
                if complete_on is None:
                    closed_here.append(f"{seed.name}: {label}")
                    continue
                # Back in the list: when it returned is not known, only that it had by now.
                start = complete_on
                reopened.append(label)
        else:
            match = next(
                (
                    row
                    for row in own
                    if row.mapping_id not in claimed
                    and overlap(row, listing)
                    # The open row is the current period when the file lists that too.
                    and (row.valid_to is not None or (entity.entity_id, key) not in held)
                ),
                None,
            )
        if match is not None:
            claimed.add(match.mapping_id)
            counts["mappings_existing"] += 1
            before = match.valid_from, match.valid_to
            # The exchange's own dates replace unknown ones and ones seen from a list, but a
            # period that began again never reaches back over the one that ended before it.
            if start and not any(
                row is not match and row.valid_to and start < row.valid_to for row in own
            ):
                match.valid_from = start
            match.valid_to = listing.valid_to
            if before[1] is None and match.valid_to:
                closed.append(label)
            elif before != (match.valid_from, match.valid_to):
                counts["mappings_dated"] += 1
            session.flush()
            continue
        owner = next((row.entity_id for row in rows if row.valid_to == listing.valid_to), None)
        if owner is not None:
            conflicts.append(f"{seed.name}: {label} belongs to {owner}")
            continue
        identity = "|".join((entity.entity_id, key[0], key[1], key[2] or ""))
        if own:
            identity += f"|{start or ''}/{listing.valid_to or ''}"
        row = AssetMappingRow(
            mapping_id=stable("map", identity),
            entity_id=entity.entity_id,
            scheme=listing.scheme,
            identifier=listing.identifier,
            venue=listing.venue,
            created_at=now,
            valid_from=start,
            valid_to=listing.valid_to,
        )
        session.add(row)
        session.flush()
        claimed.add(row.mapping_id)
        counts["mappings_created"] += 1
    for entity_id, seed in entities.items():
        for row in session.scalars(
            select(AssetMappingRow)
            .where(AssetMappingRow.entity_id == entity_id, AssetMappingRow.valid_to.is_(None))
            .order_by(AssetMappingRow.scheme, AssetMappingRow.identifier, AssetMappingRow.venue)
        ):
            if (entity_id, key_of(row)) not in held:
                stale.append(f"{seed.name}: {describe(*key_of(row))}")
    shared = (
        session.scalars(
            select(EntityNameRow.key)
            .where(EntityNameRow.key.in_(touched))
            .group_by(EntityNameRow.key)
            .having(func.count() > 1)
            .order_by(EntityNameRow.key)
        ).all()
        if touched
        else []
    )
    return SeedReport(
        **counts,
        shared_keys=tuple(shared),
        listing_conflicts=tuple(conflicts),
        listings_not_in_file=tuple(stale),
        mappings_closed=tuple(closed),
        mappings_reopened=tuple(reopened),
        listings_closed_here=tuple(closed_here),
    )
