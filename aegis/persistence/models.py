"""Foundation storage schema. Domain/API models remain independent of the ORM."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    cast,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Versioned:
    schema_version: Mapped[str] = mapped_column(String(16), default="1", server_default="1")


class SourceRow(Versioned, Base):
    __tablename__ = "sources"
    source_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(512))
    kind: Mapped[str] = mapped_column(String(32))
    url: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RawObjectRow(Versioned, Base):
    __tablename__ = "raw_objects"
    raw_object_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    bucket: Mapped[str] = mapped_column(String(512))
    key: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    content_type: Mapped[str] = mapped_column(String(512))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("size_bytes >= 0", name="raw_object_size"),
        CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name="raw_object_hash"),
        UniqueConstraint("bucket", "key", name="raw_object_location"),
    )


class IngestionRow(Versioned, Base):
    __tablename__ = "ingestions"
    ingestion_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.source_id"), index=True)
    raw_object_id: Mapped[str] = mapped_column(ForeignKey("raw_objects.raw_object_id"))
    source_url: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    idempotency_key: Mapped[str] = mapped_column(String(512))
    __table_args__ = (
        UniqueConstraint("source_id", "idempotency_key", name="ingestion_dedup"),
        CheckConstraint("ingested_at >= first_seen_at", name="ingestion_time_order"),
    )


class DocumentRow(Versioned, Base):
    __tablename__ = "documents"
    document_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    ingestion_id: Mapped[str] = mapped_column(ForeignKey("ingestions.ingestion_id"), index=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.source_id"), index=True)
    title: Mapped[str] = mapped_column(String(512))
    text: Mapped[str] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(35))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revision: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    # Stamped by AnalysisPipeline.sign. available_at is the first signed run and never
    # moves; last_signed_at is the latest one and is the incremental feed's position.
    # Both stay out of NewsDocument on purpose: the signed normalization hash covers that
    # model, so a field written after signing would make every verification fail.
    available_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The transaction id of the latest signing run. The feed orders by it and returns a
    # row only once every older transaction has finished, so a slow commit is delayed,
    # never skipped. See aegis.intelligence.feed.
    signed_xid: Mapped[int | None] = mapped_column(BigInteger)
    # Set by aegis.jobs.withdraw. A withdrawn document stays in the feed as a tombstone.
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    withdrawal_reason: Mapped[str | None] = mapped_column(String(200))
    __table_args__ = (
        CheckConstraint("revision >= 1", name="document_revision"),
        CheckConstraint(
            "ingested_at >= first_seen_at AND created_at >= ingested_at", name="document_time_order"
        ),
        CheckConstraint(
            "(available_at IS NULL) = (last_signed_at IS NULL) AND "
            "(available_at IS NULL OR "
            "(available_at >= created_at AND last_signed_at >= available_at))",
            name="document_availability",
        ),
        CheckConstraint(
            "(signed_xid IS NULL) = (last_signed_at IS NULL)", name="document_signed_xid"
        ),
        CheckConstraint(
            "(withdrawn_at IS NULL) = (withdrawal_reason IS NULL) AND "
            "(withdrawn_at IS NULL OR last_signed_at IS NOT NULL)",
            name="document_withdrawal",
        ),
        Index("document_feed_position", "last_signed_at", "document_id"),
        Index("document_feed_xid", "signed_xid", "document_id"),
    )


def current_xid() -> Any:
    """SQL for the running transaction's 64-bit id, as a BIGINT."""
    return cast(cast(func.pg_current_xact_id(), Text), BigInteger)


def finished_below() -> Any:
    """SQL for the oldest transaction id still running: every id below it has ended."""
    return cast(cast(func.pg_snapshot_xmin(func.pg_current_snapshot()), Text), BigInteger)


class MediaAssetRow(Versioned, Base):
    __tablename__ = "media_assets"
    media_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    ingestion_id: Mapped[str] = mapped_column(ForeignKey("ingestions.ingestion_id"), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    raw_object_id: Mapped[str] = mapped_column(ForeignKey("raw_objects.raw_object_id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EntityRow(Versioned, Base):
    __tablename__ = "entities"
    entity_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    canonical_name: Mapped[str] = mapped_column(String(512))
    kind: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EntityNameRow(Base):
    """Match keys under which an entity can be found: its name and its aliases.

    Resolution looks candidates up here by key, so its cost follows the mentions in a
    document and not the number of entities. Keys come from resolution.match_keys.
    """

    __tablename__ = "entity_names"
    entity_id: Mapped[str] = mapped_column(ForeignKey("entities.entity_id"), primary_key=True)
    key: Mapped[str] = mapped_column(String(512), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("kind IN ('name', 'alias')", name="entity_name_kind"),
        CheckConstraint("key <> ''", name="entity_name_key"),
        Index("entity_name_lookup", "key"),
    )


class DocumentMediaLinkRow(Versioned, Base):
    __tablename__ = "document_media"
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.document_id"), primary_key=True)
    media_id: Mapped[str] = mapped_column(
        ForeignKey("media_assets.media_id"), primary_key=True, index=True
    )


class AnalysisRow(Versioned, Base):
    __tablename__ = "analyses"
    analysis_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.document_id"), index=True)
    analysis_type: Mapped[str] = mapped_column(String(32))
    provider: Mapped[str] = mapped_column(String(512))
    model_name: Mapped[str] = mapped_column(String(512))
    model_version: Mapped[str] = mapped_column(String(512))
    configuration_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    outputs: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    __table_args__ = (
        CheckConstraint("available_at >= created_at", name="analysis_time_order"),
        CheckConstraint(
            "configuration_hash ~ '^[0-9a-f]{64}$'", name="analysis_configuration_hash"
        ),
        CheckConstraint(
            "jsonb_typeof(outputs) = 'array' AND jsonb_array_length(outputs) > 0",
            name="analysis_outputs",
        ),
    )


class EntityMentionRow(Versioned, Base):
    __tablename__ = "entity_mentions"
    mention_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.document_id"), index=True)
    entity_id: Mapped[str | None] = mapped_column(ForeignKey("entities.entity_id"), index=True)
    surface: Mapped[str] = mapped_column(String(512))
    start_offset: Mapped[int] = mapped_column(Integer)
    end_offset: Mapped[int] = mapped_column(Integer)
    evidence_kind: Mapped[str] = mapped_column(String(32))
    analysis_id: Mapped[str | None] = mapped_column(ForeignKey("analyses.analysis_id"))
    __table_args__ = (
        CheckConstraint("start_offset >= 0 AND end_offset > start_offset", name="mention_span"),
        CheckConstraint(
            "(evidence_kind = 'fact' AND analysis_id IS NULL) OR "
            "(evidence_kind = 'model_output' AND analysis_id IS NOT NULL)",
            name="mention_evidence",
        ),
    )


class AssetMappingRow(Versioned, Base):
    __tablename__ = "asset_mappings"
    mapping_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    entity_id: Mapped[str] = mapped_column(ForeignKey("entities.entity_id"), index=True)
    scheme: Mapped[str] = mapped_column(String(32))
    identifier: Mapped[str] = mapped_column(String(512))
    venue: Mapped[str | None] = mapped_column(String(512))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Days in the exchange's calendar; the end is exclusive. Null is unknown or still open
    # (aegis/entities/validity.py).
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    __table_args__ = (
        CheckConstraint(
            "scheme <> 'exchange_symbol' OR venue IS NOT NULL", name="asset_mapping_venue"
        ),
        CheckConstraint("valid_from < valid_to", name="asset_mapping_validity"),
        # An open listing maps to one entity, so the entity is not part of the identity.
        # Closed periods may repeat the listing.
        Index(
            "asset_mapping_listing_period",
            "scheme",
            "identifier",
            "venue",
            "valid_to",
            unique=True,
            postgresql_nulls_not_distinct=True,
        ),
    )


class NewsEventRow(Versioned, Base):
    __tablename__ = "events"
    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    summary: Mapped[str] = mapped_column(String(512))
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    evidence_kind: Mapped[str] = mapped_column(String(32))
    analysis_id: Mapped[str | None] = mapped_column(ForeignKey("analyses.analysis_id"))
    __table_args__ = (
        CheckConstraint("revision >= 1", name="event_revision"),
        CheckConstraint("available_at >= created_at", name="event_time_order"),
        CheckConstraint(
            "(evidence_kind = 'fact' AND analysis_id IS NULL) OR "
            "(evidence_kind = 'model_output' AND analysis_id IS NOT NULL)",
            name="event_evidence",
        ),
    )


class ProvenanceRow(Versioned, Base):
    __tablename__ = "provenance_records"
    provenance_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    subject_id: Mapped[str] = mapped_column(String(512), index=True)
    input_ids: Mapped[list[str]] = mapped_column(JSONB)
    operation: Mapped[str] = mapped_column(String(512))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    content_hash: Mapped[str] = mapped_column(String(64))
    analysis_id: Mapped[str | None] = mapped_column(ForeignKey("analyses.analysis_id"))
    __table_args__ = (CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="provenance_hash"),)


class OutboxRow(Base):
    __tablename__ = "outbox_events"
    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(512))
    event_version: Mapped[str] = mapped_column(String(16))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    producer: Mapped[str] = mapped_column(String(512))
    correlation_id: Mapped[str] = mapped_column(String(128))
    idempotency_key: Mapped[str] = mapped_column(String(512))
    envelope: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP")
    )
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    __table_args__ = (
        UniqueConstraint("producer", "event_type", "idempotency_key", name="outbox_dedup"),
        CheckConstraint("attempts >= 0", name="outbox_attempts"),
        Index("outbox_pending", "created_at", postgresql_where=text("dispatched_at IS NULL")),
    )


for name, column, target in (
    ("event_entities", "entity_id", "entities.entity_id"),
    ("event_documents", "document_id", "documents.document_id"),
):
    Table(
        name,
        Base.metadata,
        Column("event_id", String(64), primary_key=True),
        Column("revision", Integer, primary_key=True),
        Column(column, String(64), ForeignKey(target), primary_key=True),
        ForeignKeyConstraint(["event_id", "revision"], ["events.event_id", "events.revision"]),
    )

# Canonical wire identifier and version validation also applies to direct SQL writers.
ID_PREFIXES = {
    "source_id": "src",
    "raw_object_id": "raw",
    "ingestion_id": "ing",
    "document_id": "doc",
    "media_id": "media",
    "entity_id": "ent",
    "analysis_id": "ana",
    "mention_id": "mention",
    "mapping_id": "map",
    "provenance_id": "prov",
}
for table in Base.metadata.tables.values():
    for key_column in table.primary_key.columns:
        prefix = "msg" if table.name == "outbox_events" else ID_PREFIXES.get(key_column.name)
        if key_column.name == "event_id" and table.name != "outbox_events":
            prefix = "evt"
        if prefix:
            pattern = (
                f"^{prefix}_[0-9a-f]{{8}}-[0-9a-f]{{4}}-[0-9a-f]{{4}}-[0-9a-f]{{4}}-[0-9a-f]{{12}}$"
            )
            table.append_constraint(
                CheckConstraint(
                    f"{key_column.name} ~ '{pattern}'",
                    name=f"{table.name}_{key_column.name}_format",
                )
            )
    if "schema_version" in table.c:
        table.append_constraint(
            CheckConstraint("schema_version = '1'", name=f"{table.name}_schema_version")
        )
