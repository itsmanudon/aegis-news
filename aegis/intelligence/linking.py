"""Entity linking to ISIN with a 0-100 relevance score (N2a).

Each entity a document is about gets one row: its ISIN when it is a listed company, how
central it is to the document, and how it was found. The design follows professional news
analytics (RavenPack, LSEG MarketPsych): one story, many entities; relevance 100 for the
story's subject and near 0 for a passing mention; consumers usually keep 75 and above.

Where the entities come from:

* **The filing's company.** An exchange filing is about the company that filed it. It is
  found by the BSE scrip code (exact), else by the company name the feed gives (one
  entity must own that name), else by the NSE symbol read from the attachment's file
  name, which is only a hint, so it is used alone only when the name finds nothing.
* **The headline.** Document text excludes the headline, so the headline is scanned here:
  every run of capitalised words is looked up among stored names and resolved with the
  same resolver rules as the body.
* **The body.** The resolver's links for the body's extracted mentions.

Relevance, revision 2 (rules, not a trained model):

====================================================  =========
The filing's own company                              100
A filing's headline: anyone else                      70
News headline: a short name another company shares    70
News headline: the only linked entity there           100
News headline: the first of several                   90
News headline: any other                              80
Body only, first mention in the opening 300 chars     60, +5 a further mention, at most 70
Body only, later                                      40, +5 a further mention, at most 70
====================================================  =========

So a row of 75 or more means the entity filed the document, or is in a news headline.
Consumers alert from 75, and a filing names its rating agency, registrar, lender and
exchange as readily as its own company. So in a filing only the filer passes 75, and when
the filer is unknown nobody does (revision 1 gave the others 80 to 100).
"""

import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

from aegis.domain.models import AnalysisResult, Entity, EntityLinkResult, NewsDocument
from aegis.intelligence.common import envelope, validate_document
from aegis.intelligence.config import ModelSpec
from aegis.intelligence.resolution import Resolver, match_keys, normalized_name
from aegis.intelligence.runtime import name_spans

LEAD_CHARS = 300
BODY_CAP = 70
# Anyone but the filer in a filing's headline, and a shared short name in the news: the top
# of a mention, below the 75 cutoff.
MENTION = 70
# "Reliance" is a short name of Reliance Industries, but "Reliance Power" and "Reliance Home
# Finance" are other companies. These words, capitalised right after a short name, name one.
# Words that also open ordinary headlines count only with one of the first after them.
COMPANY_WORDS = frozenset(
    [
        "capital",
        "communications",
        "finance",
        "financial",
        "fincorp",
        "housing",
        "infra",
        "infrastructure",
        "insurance",
        "naval",
        "nippon",
        "power",
        "projects",
        "securities",
        "trustee",
    ]
)
COMPANY_QUALIFIERS = frozenset(["commercial", "consumer", "general", "global", "home", "rural"])


@dataclass(frozen=True)
class Subject:
    """The company an exchange filing is about, and how it was identified."""

    entity_id: str
    method: str  # scrip_code, company_name or symbol


@dataclass(frozen=True)
class BodyMention:
    entity_id: str
    start_offset: int


def names_another(title: str, end: int, surface: str, entity: Entity) -> bool:
    """Whether ``surface``, a short name of ``entity`` ending at ``end``, starts another
    company's name. Never true of the entity's full name, or of a name it does not begin with
    ("RIL", "SBI")."""
    full = normalized_name(entity.canonical_name)
    if set(match_keys(surface)) & set(match_keys(entity.canonical_name)):
        return False
    if not full.startswith(normalized_name(surface) + " "):
        return False
    words = re.match(r"(?:\s+(of))?\s+([A-Z]\w*)(?:\s+([A-Z]\w*))?", title[end:])
    if words is None:
        return False
    of, first, second = (word.casefold() if word else "" for word in words.groups())
    return (
        bool(of)
        or first in COMPANY_WORDS
        or (first in COMPANY_QUALIFIERS and second in COMPANY_WORDS)
    )


def headline_entities(
    title: str,
    candidates: tuple[Entity, ...],
    names: Mapping[str, tuple[str, ...]],
    resolver: Resolver,
    *,
    exact: bool = False,
) -> tuple[list[tuple[str, int]], frozenset[str]]:
    """Entities named in ``title``, each with the offset of its first mention, in order, and
    those named only by a short name that starts another company's (``names_another``).
    ``exact`` leaves out names that only look alike (``Resolver.rank``).

    The longest span that resolves wins; a shorter span inside it is not counted again,
    so "Bharat Heavy Electricals" is not also counted as "Bharat".
    """
    if not candidates:
        return [], frozenset()
    taken: list[tuple[int, int]] = []
    found: dict[str, int] = {}
    own: set[str] = set()
    entities = {entity.entity_id: entity for entity in candidates}
    spans = sorted(name_spans(title), key=lambda span: (span[1] - span[2], span[1]))
    for surface, start, end in spans:
        if any(start < b and a < end for a, b in taken):
            continue
        entity_id, _ = resolver.choose(resolver.rank(surface, candidates, names, exact=exact))
        if entity_id is None:
            continue
        taken.append((start, end))
        found[entity_id] = min(start, found.get(entity_id, start))
        if not names_another(title, end, surface, entities[entity_id]):
            own.add(entity_id)
    ordered = sorted(found.items(), key=lambda item: (item[1], item[0]))
    return ordered, frozenset(found.keys() - own)


def headline_relevance(index: int, count: int) -> int:
    """In a news headline, among the companies it names as themselves."""
    if index > 0:
        return 80
    return 100 if count == 1 else 90


def body_relevance(offsets: list[int]) -> int:
    first = min(offsets)
    base = 60 if first < LEAD_CHARS else 40
    return min(BODY_CAP, base + 5 * (len(offsets) - 1))


class EntityLinker:
    def __init__(self) -> None:
        self.spec = ModelSpec(backend="baseline", model_name="isin-linker", revision="2")

    def link(
        self,
        document: NewsDocument,
        subject: Subject | None,
        headline: list[tuple[str, int]],
        body: list[BodyMention],
        isins: Mapping[str, str],
        *,
        filing: bool = False,
        namesakes: Collection[str] = (),
    ) -> AnalysisResult:
        """One row per entity: the filing's company, then headline, then body entities.

        ``filing`` says the document is an exchange filing, also when its filer is unknown.
        ``namesakes`` are the headline's entities named only as part of another company's name.
        Raises ``NoPredictions`` when the document is about no known entity.
        """
        validate_document(document)
        started = datetime.now(UTC)
        filing = filing or subject is not None
        offsets: dict[str, list[int]] = {}
        for mention in body:
            offsets.setdefault(mention.entity_id, []).append(mention.start_offset)
        rows: dict[str, EntityLinkResult] = {}

        def add(entity_id: str, relevance: int, basis: str, method: str) -> None:
            if entity_id in rows:
                return
            rows[entity_id] = EntityLinkResult.model_validate(
                {
                    "entity_id": entity_id,
                    "isin": isins.get(entity_id),
                    "relevance": relevance,
                    "basis": basis,
                    "method": method,
                    "mentions": len(offsets.get(entity_id, ())),
                }
            )

        if subject is not None:
            add(subject.entity_id, 100, "filing", subject.method)
        named = [
            entity_id for entity_id, _ in headline if not filing and entity_id not in namesakes
        ]
        for entity_id, _ in headline:
            relevance = (
                headline_relevance(named.index(entity_id), len(named))
                if entity_id in named
                else MENTION
            )
            add(entity_id, relevance, "headline", "headline_name")
        for entity_id, found in sorted(offsets.items(), key=lambda item: (min(item[1]), item[0])):
            add(entity_id, body_relevance(found), "body", "resolution")
        outputs = tuple(sorted(rows.values(), key=lambda row: (-row.relevance, row.entity_id)))
        return envelope(
            document,
            self.spec,
            outputs,
            started,
            {"linker": "2"},
            context={
                "lead_chars": LEAD_CHARS,
                "body_cap": BODY_CAP,
                "filing": filing,
                "subject": None if subject is None else [subject.entity_id, subject.method],
                "headline": headline,
                "namesakes": sorted(namesakes),
                "body": [[m.entity_id, m.start_offset] for m in body],
                "isins": sorted(isins.items()),
            },
        )
