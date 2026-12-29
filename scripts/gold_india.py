"""The Indian test set (N4): draft a review sheet from local documents, then check it.

    python scripts/gold_india.py draft --out ~/aegis-data/gold-india/draft.csv
    python scripts/gold_india.py check ~/aegis-data/gold-india/labels.csv \\
        --companies ~/aegis-data/instruments/india.json
    python scripts/gold_india.py template --out data/evaluation/gold_india_template.csv

`draft` picks about 300 signed documents from the local database (every distinct
headline, then exchange filings spread over feeds, polls and companies) and writes one CSV
row per document and company, pre-filled with the pipeline's own answers: the event type
(`india_event`), and each linked company with its ISIN and relevance band (`entity_link`).
Tone is left blank: the pipeline has no per-company tone yet (N3). The pre-fill is a
starting point for a person to correct, never a label in itself.

`check` validates a labelled sheet: known columns and values, one item ID per document,
ISINs in the right form (and in the company list when one is given), and a decision in
`review` on every row once the reviewer is done (`--reviewed`). It never decides whether
a label is right. Nothing is scored against the sheet until the owner has reviewed it.

The filled sheet holds publisher headlines and stays outside git (`~/aegis-data/`); only
this tool and the empty template are committed.
"""

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, get_args

from aegis.domain.models import IndiaEventLabel

COLUMNS = (
    "item_id",
    "document_id",
    "source",
    "kind",
    "feed",
    "seen_at",
    "published_at",
    "title",
    "excerpt",
    "event_type",
    "company",
    "isin",
    "relevance_band",
    "tone",
    "confidence",
    "note",
    "review",
)
EVENTS = frozenset(get_args(IndiaEventLabel))
# primary: the story is about this company (the filer; the headline's subject).
# secondary: named in the headline but not its subject. mention: in the body only, or
# in passing. The linker's scores map onto them: 90-100, 75-89, below 75.
BANDS = ("primary", "secondary", "mention")
TONES = ("positive", "negative", "neutral")
CONFIDENCE = ("high", "low")
REVIEW = ("ok", "fixed", "drop")
ISIN = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
EXCHANGES = ("BSE", "National Stock Exchange of India")
SIZE = 300
COMPANY_CAP = 2


def band(relevance: int) -> str:
    return "primary" if relevance >= 90 else "secondary" if relevance >= 75 else "mention"


@dataclass
class Item:
    document_id: str
    source: str
    seen_at: str
    published_at: str
    title: str
    text: str
    feed: str = ""
    filer: str = ""
    event_type: str = ""
    links: list[dict[str, Any]] = field(default_factory=list)

    @property
    def kind(self) -> str:
        return "filing" if self.source in EXCHANGES else "headline"


def order(document_id: str, seed: int) -> str:
    return hashlib.sha256(f"{seed}:{document_id}".encode()).hexdigest()


def headline_key(title: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", title.lower()))


def select(items: Iterable[Item], size: int = SIZE, seed: int = 11) -> list[Item]:
    """Every distinct headline, then filings to fill `size`, spread over feeds and polls.

    Filings are taken in turn from each (source, feed, poll hour) group, in an order fixed
    by `seed`, at most COMPANY_CAP per filing company, so one issuer's eighteen identical
    debt notices cannot fill the set. The same inputs always give the same set.
    """
    pool = sorted(items, key=lambda i: order(i.document_id, seed))
    chosen: list[Item] = []
    seen_titles: set[str] = set()
    for item in pool:
        if item.kind == "headline" and headline_key(item.title) not in seen_titles:
            seen_titles.add(headline_key(item.title))
            chosen.append(item)
    groups: dict[tuple[str, str, str], list[Item]] = defaultdict(list)
    for item in pool:
        if item.kind == "filing":
            groups[(item.source, item.feed, item.seen_at[:13])].append(item)
    per_company: Counter[str] = Counter()
    # Exchanges take turns, then each exchange's groups take turns: NSE's five feeds must
    # not crowd out BSE's one.
    by_source: dict[str, list[list[Item]]] = defaultdict(list)
    for key in sorted(groups):
        by_source[key[0]].append(groups[key])
    turn = {source: 0 for source in by_source}

    def take(source: str) -> Item | None:
        queues = by_source[source]
        for _ in range(len(queues)):
            queue = queues[turn[source] % len(queues)]
            turn[source] += 1
            while queue:
                item = queue.pop(0)
                company = (item.filer or item.title.split(":")[0]).lower()
                if per_company[company] < COMPANY_CAP:
                    per_company[company] += 1
                    return item
        return None

    while len(chosen) < size:
        added = False
        for source in sorted(by_source):
            taken = take(source)
            if taken is not None:
                chosen.append(taken)
                added = True
            if len(chosen) >= size:
                break
        if not added:
            break
    return sorted(chosen, key=lambda i: (i.kind, i.source, i.seen_at, i.document_id))


def excerpt(text: str, title: str, limit: int = 240) -> str:
    body = " ".join(text.split())
    if body.startswith(title):
        body = body[len(title) :].strip(" .:-")
    return body if len(body) <= limit else body[: limit - 1].rsplit(" ", 1)[0] + "…"


def rows(items: list[Item]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for number, item in enumerate(items, 1):
        base = {
            "item_id": f"IN-{number:03d}",
            "document_id": item.document_id,
            "source": item.source,
            "kind": item.kind,
            "feed": item.feed,
            "seen_at": item.seen_at,
            "published_at": item.published_at,
            "title": item.title,
            "excerpt": excerpt(item.text, item.title),
            "event_type": item.event_type,
        }
        links = sorted(item.links, key=lambda x: (-x["relevance"], x["company"]))
        empty: list[dict[str, Any] | None] = [None]
        for link in links or empty:
            row = dict.fromkeys(COLUMNS, "") | base
            if link:
                row |= {
                    "company": link["company"],
                    "isin": link.get("isin") or "",
                    "relevance_band": band(link["relevance"]),
                }
            out.append(row)
    return out


LOAD = """
with signed as (
  select d.document_id, s.name as source, d.first_seen_at, d.published_at, d.title, d.text
  from documents d join sources s on s.source_id = d.source_id
  where d.signed_xid is not null and d.withdrawn_at is null
),
latest as (
  select distinct on (a.document_id, a.analysis_type) a.document_id, a.analysis_type,
         a.outputs
  from analyses a
  where a.analysis_type in ('entity_link', 'india_event')
  order by a.document_id, a.analysis_type, a.created_at desc, a.analysis_id desc
),
filing as (
  select distinct on (pa.document_id) pa.document_id, pe.metadata_value -> 'filing' as f
  from provider_articles pa join provider_evidence pe on pe.article_id = pa.article_id
  where pe.metadata_value ? 'filing'
  order by pa.document_id, pe.acquired_at desc
)
select s.document_id, s.source, s.first_seen_at, s.published_at, s.title, s.text,
       f.f ->> 'feed' as feed, f.f ->> 'company' as filer,
       (select l.outputs -> 0 ->> 'label' from latest l
         where l.document_id = s.document_id and l.analysis_type = 'india_event') as event,
       (select l.outputs from latest l
         where l.document_id = s.document_id and l.analysis_type = 'entity_link') as links
from signed s left join filing f on f.document_id = s.document_id
"""


def load(database_url: str) -> list[Item]:
    from sqlalchemy import create_engine, text

    engine = create_engine(database_url)
    with engine.connect() as connection:
        records = connection.execute(text(LOAD)).mappings().all()
        names: dict[str, str] = dict(
            connection.execute(text("select entity_id, canonical_name from entities")).all()
        )
    items = []
    for r in records:
        links = [
            {
                "company": names.get(o["entity_id"], o["entity_id"]),
                "isin": o.get("isin"),
                "relevance": int(o["relevance"]),
            }
            for o in (r["links"] or [])
        ]
        items.append(
            Item(
                document_id=r["document_id"],
                source=r["source"],
                seen_at=r["first_seen_at"].strftime("%Y-%m-%dT%H:%MZ"),
                published_at=r["published_at"].strftime("%Y-%m-%dT%H:%MZ")
                if r["published_at"]
                else "",
                title=r["title"],
                text=r["text"],
                feed=r["feed"] or "",
                filer=r["filer"] or "",
                event_type=r["event"] or "",
                links=links,
            )
        )
    return items


def write(path: Path, records: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def check(
    records: list[dict[str, str]], isins: set[str] | None = None, reviewed: bool = False
) -> list[str]:
    """Structural problems in a labelled sheet; an empty list means it is well formed."""
    problems: list[str] = []
    documents: dict[str, str] = {}
    pairs: set[tuple[str, str]] = set()
    item_fields: dict[str, tuple[str, ...]] = {}
    for number, row in enumerate(records, 2):
        where = f"line {number} ({row.get('item_id', '?')})"
        if set(row) != set(COLUMNS):
            problems.append(f"{where}: columns differ from the template")
            continue
        item = row["item_id"]
        if not re.fullmatch(r"IN-[0-9]{3,}", item):
            problems.append(f"{where}: item_id")
        if documents.setdefault(item, row["document_id"]) != row["document_id"]:
            problems.append(f"{where}: one item_id, two documents")
        fields = (row["document_id"], row["event_type"], row["kind"])
        if item_fields.setdefault(item, fields) != fields:
            problems.append(f"{where}: event_type or kind differs between rows of one item")
        if row["kind"] not in ("filing", "headline"):
            problems.append(f"{where}: kind {row['kind']!r}")
        if row["event_type"] not in EVENTS:
            problems.append(f"{where}: event_type {row['event_type']!r}")
        company, isin = row["company"], row["isin"]
        if isin and not ISIN.fullmatch(isin):
            problems.append(f"{where}: isin {isin!r} is not an ISIN")
        elif isin and isins is not None and isin not in isins:
            problems.append(f"{where}: isin {isin} is not in the company list")
        if isin and not company:
            problems.append(f"{where}: isin without company")
        if company:
            key = (item, isin or company.lower())
            if key in pairs:
                problems.append(f"{where}: company listed twice for this item")
            pairs.add(key)
            if row["relevance_band"] not in BANDS:
                problems.append(f"{where}: relevance_band {row['relevance_band']!r}")
            if row["tone"] not in TONES:
                problems.append(f"{where}: tone {row['tone']!r}")
        elif row["relevance_band"] or row["tone"]:
            problems.append(f"{where}: band or tone without company")
        if row["confidence"] not in ("", *CONFIDENCE):
            problems.append(f"{where}: confidence {row['confidence']!r}")
        if row["review"] not in ("", *REVIEW):
            problems.append(f"{where}: review {row['review']!r}")
        if reviewed and not row["review"]:
            problems.append(f"{where}: not reviewed")
    if len(set(documents.values())) != len(documents):
        problems.append("one document under two item_ids")
    return problems


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def company_isins(path: Path) -> set[str]:
    return {
        x["identifier"]
        for seed in json.loads(path.read_text(encoding="utf-8"))
        for x in seed["listings"]
        if x.get("scheme") == "isin"
    }


def summary(records: list[dict[str, str]]) -> dict[str, Any]:
    items = {r["item_id"]: r for r in records}
    return {
        "items": len(items),
        "rows": len(records),
        "by_kind": dict(Counter(r["kind"] for r in items.values())),
        "by_source": dict(Counter(r["source"] for r in items.values())),
        "seen_days": dict(Counter(r["seen_at"][:10] for r in items.values())),
        "company_rows": sum(1 for r in records if r["company"]),
        "with_isin": sum(1 for r in records if r["isin"]),
        "events": dict(Counter(r["event_type"] for r in items.values()).most_common()),
        "tones": dict(Counter(r["tone"] for r in records if r["company"])),
        "low_confidence_items": len({r["item_id"] for r in records if r["confidence"] == "low"}),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    draft = commands.add_parser("draft", help="pick items and pre-fill them from the pipeline")
    draft.add_argument("--out", type=Path, required=True)
    draft.add_argument("--size", type=int, default=SIZE)
    draft.add_argument("--seed", type=int, default=11)
    checking = commands.add_parser("check", help="validate a labelled sheet")
    checking.add_argument("sheet", type=Path)
    checking.add_argument("--companies", type=Path, help="seed file whose ISINs are known")
    checking.add_argument("--reviewed", action="store_true", help="require a review mark")
    template = commands.add_parser("template", help="write the empty sheet")
    template.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "template":
        write(args.out, [])
        return 0
    if args.command == "draft":
        from aegis.settings import get_settings

        items = select(load(get_settings().database_url.get_secret_value()), args.size, args.seed)
        records = rows(items)
        write(args.out, records)
        print(json.dumps(summary(records), indent=2))
        return 0
    records = read(args.sheet)
    isins = company_isins(args.companies) if args.companies else None
    problems = check(records, isins, args.reviewed)
    print(json.dumps({**summary(records), "problems": problems[:50]}, indent=2))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
