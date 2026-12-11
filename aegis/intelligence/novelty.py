"""Near-duplicate clustering and novelty (N2b).

Each document is compared with the documents Aegis first saw in the 24 hours before it
(RavenPack's novelty window). Only earlier documents count, so a score never uses
anything that arrived later.

* **Cluster.** A document whose headline nearly repeats an earlier one (word-set Jaccard
  0.6 or more, small words and numbers left out) joins that document's cluster, and
  ``duplicate_of`` names it, unless the two are about different companies (both have
  entities at relevance 75 or more and share none). Otherwise it starts a cluster of its
  own, named by its id.
* **Document novelty** is 100 for the first story of a cluster in the window and halves
  with each earlier one: 100, 50, 25, 13...
* **Entity novelty**, for every linked entity: an earlier document tells the same story
  about the entity when it is in the same cluster, or when it is about the entity too
  (relevance 75 or more) and shares an event type other than ``routine`` or ``other``.
  That joins the NSE and BSE copies of one announcement, which have different
  headlines, and the news stories that follow them.

Revision 1 compares headlines, not embeddings: Aegis's baseline embeddings are hashed word
counts, no better than the word sets. A sentence-embedding model can replace
``similarity`` in a later revision.
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from aegis.domain.models import AnalysisResult, NewsDocument, NoveltyResult
from aegis.intelligence.common import envelope, validate_document
from aegis.intelligence.config import ModelSpec

WINDOW = timedelta(hours=24)
DUPLICATE = 0.6
RELEVANT = 75
DECAY = 0.5
GENERIC = frozenset({"routine", "other"})
STOP = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "has",
        "have",
        "in",
        "into",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "over",
        "that",
        "the",
        "their",
        "this",
        "to",
        "up",
        "was",
        "were",
        "will",
        "with",
        "ltd",
        "limited",
        "inc",
        "co",
        "company",
        "shares",
        "share",
        "stock",
        "stocks",
        "nse",
        "bse",
    ]
)


def tokens(title: str) -> frozenset[str]:
    words = re.findall(r"\w+", unicodedata.normalize("NFKC", title).casefold())
    return frozenset(w for w in words if len(w) > 1 and w not in STOP and not w.isdigit())


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


@dataclass(frozen=True)
class Story:
    """What novelty needs to know about one document."""

    document_id: str
    first_seen_at: datetime
    title: str
    cluster_id: str | None = None  # from its own novelty analysis; its id when absent
    relevant: frozenset[str] = field(default_factory=frozenset)  # entities at 75+
    labels: frozenset[str] = field(default_factory=frozenset)

    @property
    def cluster(self) -> str:
        return self.cluster_id or self.document_id


def related(a: Story, b: Story) -> bool:
    """False when both stories are about companies and share none.

    Exchange headlines are templates ("X Limited: INTERIM DIVIDEND - RS 1.25 PER SHARE"),
    so two companies' filings can read alike without being one story.
    """
    return not (a.relevant and b.relevant) or bool(a.relevant & b.relevant)


def score(
    current: Story, linked: Iterable[str], earlier: Iterable[Story]
) -> tuple[NoveltyResult, ...]:
    """The document's row, then one row per linked entity, sorted by entity id."""
    window = [
        story
        for story in earlier
        if story.document_id != current.document_id
        and current.first_seen_at - WINDOW <= story.first_seen_at
        and (story.first_seen_at, story.document_id) < (current.first_seen_at, current.document_id)
    ]
    own = tokens(current.title)
    best: tuple[float, datetime, str, Story] | None = None
    for story in window:
        similarity = jaccard(own, tokens(story.title))
        if similarity >= DUPLICATE and related(current, story):
            key = (-similarity, story.first_seen_at, story.document_id, story)
            if best is None or key[:3] < best[:3]:
                best = key
    duplicate = best[3] if best else None
    cluster = duplicate.cluster if duplicate else current.document_id
    # The same story: in the cluster, or a near-duplicate headline whose own analysis
    # (an older document's) never named a cluster.
    in_cluster = [
        story
        for story in window
        if story.cluster == cluster
        or (jaccard(own, tokens(story.title)) >= DUPLICATE and related(current, story))
    ]

    def novelty(count: int) -> int:
        return round(100 * DECAY**count)

    rows = [
        NoveltyResult(
            cluster_id=cluster,
            duplicate_of=duplicate.document_id if duplicate else None,
            similarity=round(-best[0], 4) if best else None,
            earlier=len(in_cluster),
            novelty=novelty(len(in_cluster)),
        )
    ]
    shared = current.labels - GENERIC
    for entity_id in sorted(set(linked)):
        same = [
            story
            for story in window
            if story in in_cluster
            or (entity_id in story.relevant and shared & (story.labels - GENERIC))
        ]
        rows.append(
            NoveltyResult(
                entity_id=entity_id,
                cluster_id=cluster,
                earlier=len(same),
                novelty=novelty(len(same)),
            )
        )
    return tuple(rows)


class NoveltyScorer:
    def __init__(self) -> None:
        self.spec = ModelSpec(backend="baseline", model_name="headline-novelty", revision="1")

    def score(
        self,
        document: NewsDocument,
        current: Story,
        linked: Iterable[str],
        earlier: list[Story],
    ) -> AnalysisResult:
        validate_document(document)
        started = datetime.now(UTC)
        linked = sorted(set(linked))
        return envelope(
            document,
            self.spec,
            score(current, linked, earlier),
            started,
            {"novelty": "1"},
            context={
                "window_hours": WINDOW / timedelta(hours=1),
                "duplicate": DUPLICATE,
                "relevant": RELEVANT,
                "decay": DECAY,
                "current": [current.document_id, sorted(current.labels)],
                "earlier": sorted(story.document_id for story in earlier),
            },
        )
