"""Incremental document feed for a downstream consumer that syncs on a schedule.

A bundle carries what the consumer stores about one document and nothing it must not:
no article text, no evidence excerpts, no embeddings.
"""

from typing import Literal

from pydantic import AwareDatetime, Field, HttpUrl

from aegis.contracts.api import Contract, CursorPagination, ResponseMeta
from aegis.domain.ids import (
    AnalysisId,
    DocumentId,
    EntityId,
    IngestionId,
    MappingId,
    NewsEventId,
    SourceId,
)
from aegis.domain.models import (
    AnalysisResult,
    Confidence,
    IndiaEventLabel,
    NonEmpty,
    Sha256,
    Source,
)


class FeedDocument(Contract):
    document_id: DocumentId
    ingestion_id: IngestionId
    source_id: SourceId
    title: NonEmpty
    url: HttpUrl | None
    language: str | None
    published_at: AwareDatetime | None
    first_seen_at: AwareDatetime
    ingested_at: AwareDatetime
    created_at: AwareDatetime
    available_at: AwareDatetime
    last_signed_at: AwareDatetime
    revision: int = Field(ge=1)


class FeedInstrument(Contract):
    entity_id: EntityId
    canonical_name: NonEmpty
    kind: Literal["organization", "person", "location", "other"]
    mapping_id: MappingId
    scheme: Literal["exchange_symbol", "isin", "provider_id"]
    identifier: NonEmpty
    venue: NonEmpty | None
    resolution_analysis_id: AnalysisId
    confidence: Confidence


class FeedEntity(Contract):
    """An entity the document resolved to, mapped to a listing or not.

    A consumer keeps these and joins them to the mapping list itself, so a mapping added
    after the document was delivered still applies to it.
    """

    entity_id: EntityId
    canonical_name: NonEmpty
    kind: Literal["organization", "person", "location", "other"]
    resolution_analysis_id: AnalysisId
    confidence: Confidence


class FeedEvent(Contract):
    event_id: NewsEventId
    revision: int = Field(ge=1)
    event_type: NonEmpty | None
    confidence: Confidence | None
    occurred_at: AwareDatetime | None
    created_at: AwareDatetime
    available_at: AwareDatetime
    evidence_kind: Literal["fact", "model_output"]
    analysis_id: AnalysisId | None


class FeedManifest(Contract):
    manifest_hash: Sha256
    key_id: NonEmpty
    signed_at: AwareDatetime


class FeedWithdrawal(Contract):
    """The document was withdrawn. Delete what you hold for it."""

    withdrawn_at: AwareDatetime
    reason: NonEmpty


class FeedItem(Contract):
    document: FeedDocument
    source: Source
    analyses: tuple[AnalysisResult, ...]
    entities: tuple[FeedEntity, ...]
    instruments: tuple[FeedInstrument, ...]
    events: tuple[FeedEvent, ...]
    manifests: tuple[FeedManifest, ...]
    # Present only on a tombstone; analyses, entities, instruments and events are then empty.
    withdrawal: FeedWithdrawal | None = None


class FeedKey(Contract):
    key_id: NonEmpty
    algorithm: Literal["Ed25519"]
    public_key_pem: NonEmpty


class FeedKeysResponse(Contract):
    data: tuple[FeedKey, ...]
    meta: ResponseMeta


class FeedResponse(Contract):
    data: tuple[FeedItem, ...]
    as_of: AwareDatetime
    pagination: CursorPagination
    resume_cursor: str = Field(min_length=1)
    meta: ResponseMeta


# Read contract v2 (N3d, 12 Dec 2026): typed company links, the India event type and
# novelty, and no sentiment until the N3 model exists. docs/feed.md, "Contract v2".


class FeedTone(Contract):
    """This company's tone in the item, from the entity tone model (N3g).

    ``score`` is P(positive) minus P(negative), from -1 to 1; ``confidence`` is the
    chosen label's probability. ``model`` names the base it was trained from.
    Absent when the stage is off or the company is named only in the body.
    """

    label: Literal["negative", "neutral", "positive"]
    score: float = Field(ge=-1, le=1, allow_inf_nan=False)
    confidence: Confidence
    model: NonEmpty
    analysis_id: AnalysisId


class FeedLink(Contract):
    """One company the document is about, from the ``entity_link`` analysis.

    ``relevance`` runs from 0 (a passing mention) to 100 (the story's subject); keep 75
    and above for "about this company". ``novelty`` is this company's novelty for the
    story (100 for the first story, halving with each earlier one), when scored.
    ``available_at`` is when the ``entity_link`` analysis that made the link was available:
    a reader that must not look ahead drops links with a later one.
    """

    entity_id: EntityId
    canonical_name: NonEmpty | None
    isin: str | None = Field(default=None, pattern=r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
    relevance: int = Field(ge=0, le=100)
    basis: Literal["filing", "headline", "body"]
    method: Literal["scrip_code", "company_name", "symbol", "headline_name", "resolution"]
    mentions: int = Field(ge=0)
    novelty: int | None = Field(default=None, ge=0, le=100)
    earlier: int | None = Field(default=None, ge=0)
    analysis_id: AnalysisId
    available_at: AwareDatetime
    sentiment: FeedTone | None = None


class FeedIndiaEvent(Contract):
    """The document's event type from India taxonomy v2 (docs/event-taxonomy.md)."""

    label: IndiaEventLabel
    confidence: Confidence
    rule: Literal["exchange_feed", "exchange_category", "keywords"]
    category: str | None = Field(default=None, max_length=512)
    analysis_id: AnalysisId


class FeedNovelty(Contract):
    """The document's near-duplicate cluster and novelty (docs/event-taxonomy.md)."""

    cluster_id: DocumentId
    duplicate_of: DocumentId | None = None
    similarity: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)
    earlier: int = Field(ge=0)
    novelty: int = Field(ge=0, le=100)
    analysis_id: AnalysisId


class MarketTiming(Contract):
    """When the document could first be acted on at NSE (issues #10 and #11).

    Computed at read time by ``aegis.intelligence.market_time``; not signed. All null for a
    document not linked to NSE or BSE. docs/feed.md, "Market timing".
    """

    session: Literal["pre_open", "regular", "post_close", "non_trading_day"] | None = Field(
        default=None,
        description="NSE session at the later of published_at and first_seen_at. Null when"
        " that year's holidays are unknown.",
    )
    tradable_from: AwareDatetime | None = Field(
        default=None,
        description="First full-session NSE open (09:15 IST) after the later of published_at"
        " and first_seen_at. Null when finding it needs a year whose holidays are unknown.",
    )
    observed_lag_seconds: int | None = Field(
        default=None,
        description="first_seen_at minus published_at. Negative when the source's time is"
        " after Aegis saw the item. Null without a published_at.",
    )
    stale_on_arrival: bool | None = Field(
        default=None,
        description="Whether the observed lag is above 48 hours. Null without a published_at.",
    )


class FeedItemV2(MarketTiming):
    """A v2 bundle: v1's fields, without sentiment, plus ``links``, ``india_event`` and
    ``novelty``. The canonical ``entity_link``, ``india_event`` and ``novelty`` analyses
    are in ``analyses`` too, so a consumer can check them against the signed manifest.
    The market timing fields are derived from the document's times and are not signed."""

    document: FeedDocument
    source: Source
    analyses: tuple[AnalysisResult, ...]
    entities: tuple[FeedEntity, ...]
    instruments: tuple[FeedInstrument, ...]
    events: tuple[FeedEvent, ...]
    links: tuple[FeedLink, ...]
    india_event: FeedIndiaEvent | None
    novelty: FeedNovelty | None
    manifests: tuple[FeedManifest, ...]
    withdrawal: FeedWithdrawal | None = None


class FeedResponseV2(Contract):
    data: tuple[FeedItemV2, ...]
    as_of: AwareDatetime
    pagination: CursorPagination
    resume_cursor: str = Field(min_length=1)
    meta: ResponseMeta


class FeedRun(Contract):
    """One signed run of a document: the analyses it signed and v2's fields from them.

    The feed served exactly this from ``manifest.signed_at`` until the next run was signed.
    """

    manifest: FeedManifest
    analyses: tuple[AnalysisResult, ...]
    links: tuple[FeedLink, ...]
    india_event: FeedIndiaEvent | None
    novelty: FeedNovelty | None


class FeedRunsResponse(Contract):
    """A document's signed runs up to ``as_of``, oldest first."""

    data: tuple[FeedRun, ...]
    as_of: AwareDatetime
    withdrawal: FeedWithdrawal | None = None
    pagination: CursorPagination
    meta: ResponseMeta
