"""Near-duplicate clustering and novelty (N2b).

Each document is compared with the earlier documents of a 24-hour window (RavenPack's
novelty window). Which of two is earlier (``before``, revision 2, issue #15):

* **A story Aegis had already scored stays ahead** of one that was linked and typed only
  afterwards, whatever time the late one claims. So a filing found a day late never
  takes "first" from what Aegis had, and a second run gives the same order as the first.
* **Otherwise by time:** when the exchange released it, for an NSE or BSE filing whose feed
  has trusted times, else when Aegis first saw it. A publisher's own time is a claim and is
  not used, nor is an exchange time after the moment Aegis saw the item.
* **On a tie** NSE goes before BSE and both before news; then first seen, then the id.

One poll reads a whole day of filings within minutes, so first-seen order inside it only
says which feed was read first. Of two copies of a story exactly one is the first.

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

It compares headlines, not embeddings: Aegis's baseline embeddings are hashed word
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
    venue: str | None = None  # XNSE or XBOM for an exchange filing
    filed_at: datetime | None = None  # the exchange's time, when its feed is trusted
    ready_at: datetime | None = None  # first linked and typed: others can compare with it
    scored_at: datetime | None = None  # first given a novelty score

    @property
    def cluster(self) -> str:
        return self.cluster_id or self.document_id

    @property
    def at(self) -> datetime:
        """The time the story is ordered by, never after Aegis saw it."""
        return min(self.filed_at, self.first_seen_at) if self.filed_at else self.first_seen_at


VENUES = {"XNSE": 0, "XBOM": 1}


def before(a: Story, b: Story) -> bool:
    """Whether ``a`` counts as earlier than ``b``. Never true both ways round."""
    if a.scored_at and b.ready_at and a.scored_at < b.ready_at:
        return True
    if b.scored_at and a.ready_at and b.scored_at < a.ready_at:
        return False
    return order(a) < order(b)


def order(story: Story) -> tuple[datetime, int, datetime, str]:
    venue = VENUES.get(story.venue or "", len(VENUES))
    return story.at, venue, story.first_seen_at, story.document_id


def counts(story: Story, current: Story) -> bool:
    """Whether ``story`` is an earlier story of ``current``'s window."""
    return (
        story.document_id != current.document_id
        and current.first_seen_at - WINDOW <= story.first_seen_at
        and current.at - WINDOW <= story.at
        and before(story, current)
    )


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
    window = [story for story in earlier if counts(story, current)]
    own = tokens(current.title)
    best: tuple[float, tuple[datetime, int, datetime, str], Story] | None = None
    for story in window:
        similarity = jaccard(own, tokens(story.title))
        if similarity >= DUPLICATE and related(current, story):
            key = (-similarity, order(story), story)
            if best is None or key[:2] < best[:2]:
                best = key
    duplicate = best[2] if best else None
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
        self.spec = ModelSpec(backend="baseline", model_name="headline-novelty", revision="2")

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
            {"novelty": "2"},
            context={
                "window_hours": WINDOW / timedelta(hours=1),
                "duplicate": DUPLICATE,
                "relevant": RELEVANT,
                "decay": DECAY,
                "current": [current.document_id, sorted(current.labels)],
                "earlier": sorted(story.document_id for story in earlier),
            },
        )
