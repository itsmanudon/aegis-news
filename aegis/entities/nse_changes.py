"""NSE's symbol-change and name-change files, read into dated history (issue #14).

Both are public CSV files on NSE's archive host, dates written ``07-MAR-2022``:

- ``symbolchange.csv``: ``NAME OF THE COMPANY, OLD SYMBOL, NEW SYMBOL, EFFECTIVE DATE``.
- ``namechange.csv``: ``SYMBOL, OLD NAME OF THE COMPANY, NEW NAME OF THE COMPANY,
  EFFECTIVE DATE``. It repeats rows, and lists most changes under today's symbol.

Neither has an ISIN, and both also cover funds, bonds and companies long delisted. So a
change is attached to a company only through its symbol in the current list, and only when
the company names agree. The rest is counted and left out, never guessed.
"""

import csv
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from aegis.intelligence.resolution import match_keys

SYMBOL_COLUMNS = ("NAME OF THE COMPANY", "OLD SYMBOL", "NEW SYMBOL", "EFFECTIVE DATE")
NAME_COLUMNS = (
    "SYMBOL",
    "OLD NAME OF THE COMPANY",
    "NEW NAME OF THE COMPANY",
    "EFFECTIVE DATE",
)


@dataclass(frozen=True)
class SymbolChange:
    company: str
    old: str
    new: str
    on: date


@dataclass(frozen=True)
class NameChange:
    symbol: str
    old: str
    new: str
    on: date


@dataclass(frozen=True)
class Period:
    """A symbol's use by one company. The end is exclusive; null is unknown or open."""

    symbol: str
    valid_from: date | None
    valid_to: date | None


@dataclass
class History:
    """What the two files say about one listed company."""

    periods: list[Period]  # the current symbol first, then back in time
    names: list[str] = field(default_factory=list)  # former names, latest first


def read(path: Path, columns: tuple[str, ...]) -> list[tuple[str, str, str, date]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = [[" ".join(cell.split()) for cell in row] for row in csv.reader(handle) if row]
    if not rows or tuple(rows[0]) != columns:
        raise ValueError(f"{path.name}: expected the columns {', '.join(columns)}")
    if any(len(row) != len(columns) for row in rows):
        raise ValueError(f"{path.name}: a row does not have {len(columns)} columns")
    # The same change can be listed twice.
    return list(
        dict.fromkeys((a, b, c, datetime.strptime(d, "%d-%b-%Y").date()) for a, b, c, d in rows[1:])
    )


def symbol_changes(path: Path) -> list[SymbolChange]:
    changes = [SymbolChange(*row) for row in read(path, SYMBOL_COLUMNS)]
    return [change for change in changes if change.old and change.new and change.old != change.new]


def name_changes(path: Path) -> list[NameChange]:
    return [NameChange(*row) for row in read(path, NAME_COLUMNS)]


def same_name(a: str, b: str) -> bool:
    return bool(set(match_keys(a)) & set(match_keys(b)))


def symbol_periods(
    symbol: str, changes: list[SymbolChange]
) -> tuple[list[Period], list[SymbolChange]]:
    """The symbols of the company that holds ``symbol`` now, and the changes between them.

    Walks back from today. The start of a period is the change that gave the company the
    symbol. It stays unknown when no change says so, and when the latest change before
    the period is another company giving that symbol up.
    """
    periods: list[Period] = []
    used: list[SymbolChange] = []
    end: date | None = None
    while True:
        taken = [c for c in changes if c.new == symbol and c not in used]
        given = [c.on for c in changes if c.old == symbol and c not in used]
        if end:
            taken = [c for c in taken if c.on <= end]
            given = [on for on in given if on <= end]
        change = max(taken, key=lambda c: c.on, default=None)
        if change and given and max(given) >= change.on:
            change = None
        start = change.on if change else None
        if start is None or start != end:  # two changes in one day leave no period between
            periods.append(Period(symbol, start, end))
        if change is None:
            return periods, used
        used.append(change)
        symbol, end = change.old, change.on


def former_names(name: str, changes: list[NameChange]) -> tuple[list[str], list[NameChange]]:
    """Former names of the company now called ``name``, latest first, and the changes that
    do not lead to it. Each change must end in the name the one after it started from: a
    symbol can have belonged to another company whose names are not this one's."""
    names: list[str] = []
    seen = [name]
    ordered = sorted(changes, key=lambda c: c.on, reverse=True)
    for index, change in enumerate(ordered):
        if same_name(change.new, seen[-1]):
            seen.append(change.old)
            if not any(same_name(change.old, known) for known in (name, *names)):
                names.append(change.old)
        elif not (
            any(same_name(change.new, known) for known in seen)
            and any(same_name(change.old, known) for known in seen)
        ):  # not a repeat of a change already followed, spelled a little differently
            return names, ordered[index:]
    return names, []


def histories(
    current: Mapping[str, str],
    symbols: list[SymbolChange],
    names: list[NameChange],
    on: date,
) -> tuple[dict[str, History], dict[str, object]]:
    """The history of every company in ``current`` (NSE symbol to name, as listed on
    ``on``), and a report. Changes after ``on`` are left out: the list predates them."""
    past = [change for change in symbols if change.on <= on]
    renamed: dict[str, list[NameChange]] = defaultdict(list)
    for change in names:
        if change.on <= on:
            renamed[change.symbol].append(change)
    by_symbol: dict[str, list[SymbolChange]] = defaultdict(list)
    for item in past:
        by_symbol[item.old].append(item)
        by_symbol[item.new].append(item)
    found: dict[str, History] = {}
    refused_symbols: list[str] = []
    refused_names: list[str] = []
    attached: set[SymbolChange] = set()
    followed = 0
    for symbol, name in sorted(current.items()):
        periods, used = symbol_periods(symbol, related(symbol, by_symbol))
        held = [symbol, *(p.symbol for p in periods if p.symbol not in current)]
        own = [change for key in dict.fromkeys(held) for change in renamed.get(key, ())]
        former, left = former_names(name, own)
        followed += len(own) - len(left)
        refused_names += [f"{c.symbol} {c.on}: {c.old} -> {c.new}" for c in left]
        # NSE keeps the company's present name on each symbol change.
        wrong = next(
            (c for c in used if not any(same_name(c.company, n) for n in (name, *former))), None
        )
        if wrong:
            refused_symbols.append(f"{wrong.old} -> {wrong.new} {wrong.on}: {wrong.company}")
            periods = [Period(symbol, None, None)]
            used = []
        attached.update(used)
        found[symbol] = History(periods, former)
    return found, {
        "symbol_changes": len(past),
        "symbol_changes_attached": len(attached),
        "symbol_changes_refused": refused_symbols,
        "name_changes": sum(map(len, renamed.values())),
        "name_changes_attached": followed,
        "name_changes_refused": refused_names,
    }


def related(symbol: str, by_symbol: Mapping[str, list[SymbolChange]]) -> list[SymbolChange]:
    """Every change that touches ``symbol`` or a symbol reachable from it backwards."""
    found: dict[SymbolChange, None] = {}
    queue, seen = [symbol], {symbol}
    while queue:
        for change in by_symbol.get(queue.pop(), ()):
            found[change] = None
            if change.old not in seen:
                seen.add(change.old)
                queue.append(change.old)
    return list(found)
