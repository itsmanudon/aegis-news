"""Tone examples, their sources, splits and the model's input pairs.

Sources:

- SEntFiN 1.0 (``SEntFiN.csv``): training only. Its headlines are The Economic Times'
  text, so the file stays in ~/aegis-data and nothing built from it (examples, splits,
  predictions) is committed, shipped or published. Run files record counts and hashes,
  never text.
- Aegis's own label sheets (the N4 format, ``scripts/gold_india.py``): usable only once
  every labelled row has been reviewed (``review`` set). The N4 sheet is not reviewed
  yet, so ``reviewed_sheet`` refuses it and nothing is scored against it (owner, 12 Dec).
"""

import ast
import csv
import hashlib
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

Label = Literal["negative", "neutral", "positive"]
LABELS: tuple[Label, ...] = ("negative", "neutral", "positive")
Split = Literal["train", "dev", "test"]
REVIEWED = ("ok", "fixed")


class DataError(ValueError):
    """A source file is malformed or not allowed for this use."""


class NotReviewed(DataError):
    """A label sheet has rows the owner has not reviewed: it may not be used yet."""


@dataclass(frozen=True)
class ToneExample:
    """One label for one entity in one item. ``group`` keys the item, so every entity
    of a headline lands in the same split."""

    source: str
    item_id: str
    text: str
    entity: str
    label: Label

    @property
    def group(self) -> str:
        return normalise(self.text)


def normalise(text: str) -> str:
    return " ".join(text.casefold().split())


def _label(value: str, where: str) -> Label:
    value = value.strip().lower()
    for label in LABELS:
        if value == label:
            return label
    raise DataError(f"{where}: tone {value!r} is not one of {', '.join(LABELS)}")


_PAIR = r"'(.+?)': '(positive|negative|neutral)'"
_DECISIONS = re.compile(r"\{" + _PAIR + r"(?:, " + _PAIR + r")*\}")


def decisions(value: str) -> dict[str, str]:
    """Parse SEntFiN's ``Decisions``: a Python dict literal of entity to tone.

    13 rows hold an unescaped apostrophe in a name (``'Moody's': 'neutral'``), which no
    literal parser reads. Those fall back to a pattern that must match the whole value.
    """
    try:
        parsed = ast.literal_eval(value)
    except (ValueError, SyntaxError):
        if not _DECISIONS.fullmatch(value.strip()):
            raise DataError("unreadable Decisions") from None
        return dict(re.findall(_PAIR, value.strip()[1:-1]))
    if not isinstance(parsed, dict):
        raise DataError("Decisions is not a mapping")
    return parsed


def sentfin(path: Path) -> list[ToneExample]:
    """SEntFiN 1.0: columns ``S No.``, ``Title``, ``Decisions`` (a Python dict literal of
    entity to tone) and ``Words``."""
    examples: list[ToneExample] = []
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        missing = {"S No.", "Title", "Decisions"} - set(reader.fieldnames or ())
        if missing:
            raise DataError(f"{path.name}: missing columns {sorted(missing)}")
        for line, row in enumerate(reader, start=2):
            where = f"{path.name} line {line}"
            try:
                parsed = decisions(row["Decisions"])
            except DataError as exc:
                raise DataError(f"{where}: {exc}") from None
            if not parsed:
                raise DataError(f"{where}: Decisions is empty")
            title = row["Title"].strip()
            if not title:
                raise DataError(f"{where}: empty title")
            for entity, tone in parsed.items():
                if not isinstance(entity, str) or not isinstance(tone, str) or not entity:
                    raise DataError(f"{where}: bad decision {entity!r}: {tone!r}")
                examples.append(
                    ToneExample("sentfin", f"SF-{row['S No.']}", title, entity, _label(tone, where))
                )
    return examples


def reviewed_sheet(path: Path) -> list[ToneExample]:
    """Aegis's own labels in the N4 sheet format: one row per company per item.

    Refuses the whole sheet while any labelled row is unreviewed, so an unreviewed gold
    set can neither train nor score a model. Rows marked ``drop`` are left out.
    """
    examples: list[ToneExample] = []
    unreviewed: list[str] = []
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        missing = {"item_id", "title", "company", "tone", "review"} - set(reader.fieldnames or ())
        if missing:
            raise DataError(f"{path.name}: missing columns {sorted(missing)}")
        for line, row in enumerate(reader, start=2):
            if not row["company"].strip():
                continue
            review = row["review"].strip().lower()
            if review not in (*REVIEWED, "drop"):
                unreviewed.append(row["item_id"])
                continue
            if review == "drop":
                continue
            examples.append(
                ToneExample(
                    "aegis",
                    row["item_id"],
                    row["title"].strip(),
                    row["company"].strip(),
                    _label(row["tone"], f"{path.name} line {line}"),
                )
            )
    if unreviewed:
        raise NotReviewed(
            f"{path.name}: {len(unreviewed)} labelled rows are not reviewed "
            f"(first {unreviewed[0]}); the owner reviews the sheet before it is used"
        )
    return examples


def split_of(group: str, seed: str = "n3", dev: int = 10, test: int = 10) -> Split:
    """Deterministic split by item: the same headline always lands in the same split."""
    bucket = int(hashlib.sha256(f"{seed}:{group}".encode()).hexdigest()[:8], 16) % 100
    if bucket < test:
        return "test"
    if bucket < test + dev:
        return "dev"
    return "train"


def split(
    examples: Iterable[ToneExample], seed: str = "n3", dev: int = 10, test: int = 10
) -> dict[Split, list[ToneExample]]:
    parts: dict[Split, list[ToneExample]] = {"train": [], "dev": [], "test": []}
    for example in examples:
        parts[split_of(example.group, seed, dev, test)].append(example)
    return parts


def pair(example: ToneExample) -> tuple[str, str]:
    """The model's input: the entity, then the text (a sentence-pair classifier)."""
    return example.entity, example.text


def summary(examples: Sequence[ToneExample]) -> dict[str, object]:
    """Counts and a fingerprint of a set of examples. Never contains text."""
    digest = hashlib.sha256()
    for example in sorted(examples, key=lambda e: (e.item_id, e.entity)):
        digest.update(f"{example.item_id}\x1f{example.entity}\x1f{example.label}\n".encode())
    return {
        "examples": len(examples),
        "items": len({e.group for e in examples}),
        "labels": dict(sorted(Counter(e.label for e in examples).items())),
        "sha256": digest.hexdigest(),
    }


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
