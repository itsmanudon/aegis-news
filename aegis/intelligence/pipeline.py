"""Transactional integration of immutable predictions and permitted materializations."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from botocore.exceptions import ClientError
from pydantic import BaseModel
from sqlalchemy import cast, func, select, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

from aegis.contracts.events import AnalysisCompletedEvent, NewsEventCreatedEvent
from aegis.domain.ids import new_id
from aegis.domain.models import (
    AnalysisResult,
    Entity,
    EntityExtractionResult,
    EntityLinkResult,
    EntityMention,
    EntityResolutionResult,
    EventExtractionResult,
    IndiaEventResult,
    NewsDocument,
    NewsEvent,
    NoveltyResult,
    ProvenanceRecord,
)
from aegis.entities.materialize import materialize_mentions
from aegis.entities.validity import PREFERENCE, document_day, valid_on
from aegis.events.outbox import stage_event
from aegis.ingestion.repository import IngestionRepository, document_value, object_value
from aegis.intelligence.linking import BodyMention, headline_entities
from aegis.intelligence.novelty import RELEVANT, Story, counts
from aegis.intelligence.novelty import WINDOW as NOVELTY_WINDOW
from aegis.intelligence.persistence import append_analysis, from_row
from aegis.intelligence.resolution import Resolver, match_keys
from aegis.intelligence.runtime import name_spans
from aegis.intelligence.subjects import (
    LinkingContext,
    company_list_loaded,
    filing_of,
    filing_subject,
    filing_venue,
    is_filing,
)
from aegis.media.storage import ObjectStorage
from aegis.persistence.models import (
    AnalysisRow,
    AssetMappingRow,
    Base,
    DocumentMediaLinkRow,
    DocumentRow,
    EntityMentionRow,
    EntityNameRow,
    EntityRow,
    IngestionRow,
    MediaAssetRow,
    NewsEventRow,
    ProvenanceRow,
    RawObjectRow,
    current_xid,
)
from aegis.provenance.service import (
    ProvenanceService,
    SignedManifest,
    VerificationResult,
    canonical,
)
from aegis.security.persistence import SignedManifestRow

# Up to this many entities, every entity is a candidate, which is how resolution worked
# before name keys existed. Beyond it, candidates come only from the key lookup.
SMALL_UNIVERSE = 1000
MAX_CANDIDATES = 200
# Documents novelty compares one document with, those first seen nearest to it first.
MAX_EARLIER = 5000


def stable_id(prefix: str, identity: str) -> str:
    return f"{prefix}_{uuid5(NAMESPACE_URL, identity)}"


def signature_id(run_key: str) -> str:
    """The provenance record of the document a run signed. It exists only once signed."""
    return stable_id("prov", f"{run_key}:document")


def record[T: BaseModel](model: type[T], row: Any) -> T:
    return model.model_validate({k: getattr(row, k) for k in model.model_fields})


def event_value(session: Session, row: NewsEventRow) -> NewsEvent:
    links: dict[str, tuple[str, ...]] = {}
    for name, column in (("document", "document_id"), ("entity", "entity_id")):
        table = Base.metadata.tables["event_documents" if name == "document" else "event_entities"]
        links[f"{name}_ids"] = tuple(
            session.scalars(
                select(table.c[column])
                .where(table.c.event_id == row.event_id, table.c.revision == row.revision)
                .order_by(table.c[column])
            )
        )
    return NewsEvent.model_validate(
        {
            **{k: getattr(row, k) for k in NewsEvent.model_fields if k not in links},
            **links,
        }
    )


class AnalysisPipeline:
    def __init__(
        self, repository: IngestionRepository, provenance: ProvenanceService, key_id: str
    ) -> None:
        self.repository, self.provenance, self.key_id = repository, provenance, key_id
        self.list_loaded = False

    def unlinkable(self, session: Session) -> bool:
        """True until the Indian company list is loaded, when no filing is linked."""
        # Counting takes about 10 ms once it is. A loaded list stays loaded: seeding never
        # deletes, and closes at most 100 listings (registry.CLOSE_LIMIT).
        self.list_loaded = self.list_loaded or company_list_loaded(session)
        return not self.list_loaded

    def existing(self, analysis_id: str) -> AnalysisResult | None:
        with self.repository.sessions() as session:
            row = session.get(AnalysisRow, analysis_id)
            return from_row(row) if row else None

    def mention_kinds(self, document_id: str, extraction_id: str) -> dict[str, str | None]:
        """The kind the extraction predicted for each of its mentions, by mention id."""
        with self.repository.sessions() as session:
            extraction = session.get(AnalysisRow, extraction_id)
            if extraction is None or extraction.document_id != document_id:
                return {}
            spans = {
                (output.start_offset, output.end_offset): output.predicted_kind
                for output in from_row(extraction).outputs
                if isinstance(output, EntityExtractionResult)
            }
            return {
                row.mention_id: spans.get((row.start_offset, row.end_offset))
                for row in session.scalars(
                    select(EntityMentionRow).where(
                        EntityMentionRow.document_id == document_id,
                        EntityMentionRow.analysis_id == extraction_id,
                    )
                )
            }

    def context(
        self, document_id: str, extraction_id: str
    ) -> tuple[tuple[EntityMention, ...], tuple[Entity, ...], dict[str, tuple[str, ...]]]:
        """Mentions of one extraction, the entities they could mean, and those names."""
        with self.repository.sessions() as session:
            mentions = tuple(
                record(EntityMention, row)
                for row in session.scalars(
                    select(EntityMentionRow)
                    .where(
                        EntityMentionRow.document_id == document_id,
                        EntityMentionRow.analysis_id == extraction_id,
                    )
                    .order_by(EntityMentionRow.mention_id)
                )
            )
            filing = is_filing(session, document_id)
            if filing and self.unlinkable(session):
                return mentions, (), {}
            candidates, names = self.candidates(
                session, [m.surface for m in mentions], keyed_only=filing
            )
            return mentions, candidates, names

    def is_filing(self, document_id: str) -> bool:
        with self.repository.sessions() as session:
            return is_filing(session, document_id)

    @staticmethod
    def candidates(
        session: Session, surfaces: list[str], *, keyed_only: bool = False
    ) -> tuple[tuple[Entity, ...], dict[str, tuple[str, ...]]]:
        """The entities ``surfaces`` could name, and the stored names of each.

        ``keyed_only`` never offers a small set whole: for Indian filings, where scoring
        near-miss spellings links one company's filing to another.
        """
        # Candidates are curated canonical records, never synthesized from model spans.
        # They are found by key: every entity whose stored name or alias equals a
        # mention's match key. That is an index lookup per mention, so the cost does
        # not grow with the number of entities.
        keys = {key for surface in surfaces for key in match_keys(surface)}
        ids = (
            set(
                session.scalars(
                    select(EntityNameRow.entity_id)
                    .where(EntityNameRow.key.in_(keys))
                    .order_by(EntityNameRow.entity_id)
                    .limit(MAX_CANDIDATES)
                )
            )
            if keys
            else set()
        )
        # A small curated set is also offered whole, as before, so entities written
        # without name keys (fixtures, the demo seed) still resolve and near-miss
        # spellings can be scored. Past this size only keyed entities are reachable.
        if not keyed_only:
            small = list(
                session.scalars(
                    select(EntityRow.entity_id)
                    .order_by(EntityRow.entity_id)
                    .limit(SMALL_UNIVERSE + 1)
                )
            )
            if len(small) <= SMALL_UNIVERSE:
                ids.update(small)
        candidates = tuple(
            record(Entity, row)
            for row in session.scalars(
                select(EntityRow).where(EntityRow.entity_id.in_(ids)).order_by(EntityRow.entity_id)
            )
        )
        names: dict[str, list[str]] = {}
        for name in session.scalars(
            select(EntityNameRow)
            .where(EntityNameRow.entity_id.in_(ids))
            .order_by(EntityNameRow.entity_id, EntityNameRow.key)
        ):
            names.setdefault(name.entity_id, []).append(name.key)
        return candidates, {key: tuple(value) for key, value in names.items()}

    def linking_context(self, document_id: str, run_key: str) -> LinkingContext:
        """What the linker needs: the filing's company, headline entities, body links, ISINs.

        Body links come from this run's resolution analysis. Mappings and names are read
        as stored now, when the link analysis is made; its ``available_at`` records that.
        Of those mappings, only the ones valid on the document's own day are used.
        A filing gets nothing until the Indian company list is loaded.
        """
        resolver = Resolver()
        with self.repository.sessions() as session:
            document = document_value(session.get(DocumentRow, document_id))  # type: ignore[arg-type]
            day = document_day(document.published_at, document.first_seen_at)
            filing = is_filing(session, document_id)
            if filing and self.unlinkable(session):
                return LinkingContext(document, None, [], [], {}, filing=True)
            subject = filing_subject(session, filing_of(session, document_id), day)
            spans = [surface for surface, _, _ in name_spans(document.title)]
            candidates, names = self.candidates(session, spans, keyed_only=filing)
            headline, namesakes = headline_entities(
                document.title, candidates, names, resolver, exact=filing
            )
            body: list[BodyMention] = []
            resolution = session.get(AnalysisRow, stable_id("ana", f"{run_key}:resolution"))
            if resolution is not None and resolution.document_id == document_id:
                linked = {
                    output.mention_id: output.entity_id
                    for output in from_row(resolution).outputs
                    if isinstance(output, EntityResolutionResult) and output.entity_id
                }
                for mention in session.scalars(
                    select(EntityMentionRow).where(EntityMentionRow.mention_id.in_(linked))
                ):
                    body.append(BodyMention(linked[mention.mention_id], mention.start_offset))
            ids = {entity_id for entity_id, _ in headline} | {m.entity_id for m in body}
            if subject is not None:
                ids.add(subject.entity_id)
            isins: dict[str, str] = {}
            for mapping in session.scalars(
                select(AssetMappingRow)
                .where(
                    AssetMappingRow.entity_id.in_(ids),
                    AssetMappingRow.scheme == "isin",
                    valid_on(day),
                )
                .order_by(AssetMappingRow.entity_id, *PREFERENCE)
            ):
                isins.setdefault(mapping.entity_id, mapping.identifier)
            return LinkingContext(
                document, subject, headline, body, isins, filing=filing, namesakes=namesakes
            )

    def filing(self, document_id: str) -> tuple[NewsDocument, dict[str, Any] | None]:
        """The document and the filing metadata its collector stored, if it is a filing."""
        with self.repository.sessions() as session:
            document = document_value(session.get(DocumentRow, document_id))  # type: ignore[arg-type]
            return document, filing_of(session, document_id)

    def tone_context(
        self, document_id: str, run_key: str, bases: tuple[str, ...]
    ) -> tuple[NewsDocument, list[tuple[str, str]]]:
        """The document and this run's linked companies to score for tone (N3g).

        Only links whose ``basis`` is in ``bases``, most relevant first, each with its
        canonical name as stored now.
        """
        with self.repository.sessions() as session:
            document = document_value(session.get(DocumentRow, document_id))  # type: ignore[arg-type]
            row = session.get(AnalysisRow, stable_id("ana", f"{run_key}:linking"))
            links = sorted(
                (
                    output
                    for output in (
                        from_row(row).outputs
                        if row is not None and row.document_id == document_id
                        else ()
                    )
                    if isinstance(output, EntityLinkResult) and output.basis in bases
                ),
                key=lambda link: (-link.relevance, str(link.entity_id)),
            )
            ids = [str(link.entity_id) for link in links]
            names = {
                entity.entity_id: entity.canonical_name
                for entity in session.scalars(select(EntityRow).where(EntityRow.entity_id.in_(ids)))
            }
            return document, [(entity, names[entity]) for entity in ids if entity in names]

    def novelty_context(
        self, document_id: str, run_key: str
    ) -> tuple[NewsDocument, Story, list[str], list[Story]]:
        """This document as a story, its linked entities, and the stories before it.

        This run's links and event types describe the document; earlier documents are
        described by their latest link, event and novelty analyses. ``novelty.before`` says
        which are earlier. A document still being analysed is left out: it will find this
        one already scored, and count it.
        """
        with self.repository.sessions() as session:
            document = document_value(session.get(DocumentRow, document_id))  # type: ignore[arg-type]
            own = {
                kind: session.get(AnalysisRow, stable_id("ana", f"{run_key}:{task}"))
                for kind, task in (("entity_link", "linking"), ("india_event", "india_events"))
            }
            links = [
                output
                for row in (own["entity_link"],)
                if row is not None and row.document_id == document_id
                for output in from_row(row).outputs
                if isinstance(output, EntityLinkResult)
            ]
            labels = frozenset(
                output.label
                for row in (own["india_event"],)
                if row is not None and row.document_id == document_id
                for output in from_row(row).outputs
                if isinstance(output, IndiaEventResult)
            )
            distance = func.abs(
                func.extract("epoch", DocumentRow.first_seen_at - document.first_seen_at)
            )
            near = self.stories(
                session,
                # Filings of one poll are ordered by the exchange's time, so an earlier one
                # may have been seen a little later.
                DocumentRow.first_seen_at.between(
                    document.first_seen_at - NOVELTY_WINDOW,
                    document.first_seen_at + NOVELTY_WINDOW,
                ),
                (DocumentRow.document_id != document_id, distance, DocumentRow.document_id),
            )
            current = replace(
                near.pop(document_id),
                relevant=frozenset(link.entity_id for link in links if link.relevance >= RELEVANT),
                labels=labels,
            )
            found = [s for s in near.values() if s.ready_at is not None and counts(s, current)]
            ids = [story.document_id for story in found]
            latest = (
                select(AnalysisRow)
                .where(
                    AnalysisRow.document_id.in_(ids),
                    AnalysisRow.analysis_type.in_(("entity_link", "india_event", "novelty")),
                )
                .order_by(
                    AnalysisRow.document_id,
                    AnalysisRow.analysis_type,
                    AnalysisRow.created_at.desc(),
                    AnalysisRow.analysis_id.desc(),
                )
                .distinct(AnalysisRow.document_id, AnalysisRow.analysis_type)
            )
            relevant: dict[str, set[str]] = {}
            tags: dict[str, set[str]] = {}
            clusters: dict[str, str] = {}
            for row in session.scalars(latest) if ids else ():
                for output in from_row(row).outputs:
                    if isinstance(output, EntityLinkResult) and output.relevance >= RELEVANT:
                        relevant.setdefault(row.document_id, set()).add(output.entity_id)
                    elif isinstance(output, IndiaEventResult):
                        tags.setdefault(row.document_id, set()).add(output.label)
                    elif isinstance(output, NoveltyResult) and output.entity_id is None:
                        clusters[row.document_id] = output.cluster_id
            earlier = [
                replace(
                    story,
                    cluster_id=clusters.get(story.document_id),
                    relevant=frozenset(relevant.get(story.document_id, ())),
                    labels=frozenset(tags.get(story.document_id, ())),
                )
                for story in found
            ]
            return document, current, [link.entity_id for link in links], earlier

    @staticmethod
    def stories(session: Session, where: Any, nearest: tuple[Any, ...]) -> dict[str, Story]:
        """Documents as stories, by id, with the times that say which is earlier."""
        rows = session.execute(
            select(
                DocumentRow.document_id,
                DocumentRow.title,
                DocumentRow.published_at,
                DocumentRow.first_seen_at,
                DocumentRow.created_at,
                DocumentRow.available_at,
                IngestionRow.idempotency_key,
            )
            .join(IngestionRow, IngestionRow.ingestion_id == DocumentRow.ingestion_id)
            .where(where)
            .order_by(*nearest)
            .limit(MAX_EARLIER + 1)
        ).all()
        times = {
            (row.document_id, row.analysis_type): row
            for row in session.execute(
                select(
                    AnalysisRow.document_id,
                    AnalysisRow.analysis_type,
                    # A score reads the other stories just before its created_at.
                    func.min(AnalysisRow.created_at).label("started"),
                    func.min(AnalysisRow.available_at).label("done"),
                )
                .where(
                    AnalysisRow.document_id.in_([row.document_id for row in rows]),
                    AnalysisRow.analysis_type.in_(("india_event", "novelty")),
                )
                .group_by(AnalysisRow.document_id, AnalysisRow.analysis_type)
            )
        }
        found: dict[str, Story] = {}
        for row in rows:
            typed = times.get((row.document_id, "india_event"))
            novelty = times.get((row.document_id, "novelty"))
            ready = typed.done if typed else None
            scored = novelty.started if novelty else None
            signed = row.available_at
            if signed is not None:
                # Signed before event types or novelty existed (12 Dec 2026): Aegis had it
                # from the start, and its signing is when readers had it.
                ready = ready if ready and ready <= signed else row.created_at
                scored = min(scored or signed, signed)
            venue = filing_venue(row.idempotency_key)
            found[row.document_id] = Story(
                row.document_id,
                row.first_seen_at,
                row.title,
                venue=venue,
                # The collector leaves published_at empty when the feed's times are not
                # trusted (``trust_times`` in data/feeds/india.json).
                filed_at=row.published_at if venue else None,
                ready_at=ready,
                scored_at=scored,
            )
        return found

    def persist(self, document: NewsDocument, analysis: AnalysisResult, correlation_id: str) -> str:
        with self.repository.sessions.begin() as session:
            IngestionRepository.lock(session, analysis.analysis_id)
            if session.get(AnalysisRow, analysis.analysis_id):
                return analysis.analysis_id
            append_analysis(session, analysis)
            session.flush()
            if analysis.analysis_type == "entity_extraction":
                for extracted in materialize_mentions(document, analysis):
                    session.add(EntityMentionRow(**extracted.model_dump()))
            for index, output in enumerate(analysis.outputs):
                if isinstance(output, EntityResolutionResult):
                    mention = session.get(EntityMentionRow, output.mention_id)
                    if mention is None or mention.document_id != document.document_id:
                        raise ValueError("resolution mention does not belong to document")
                    # Keep extraction rows immutable in meaning; resolution links live in this
                    # immutable analysis. Queries join outputs to curated entities.
                    if output.entity_id and session.get(EntityRow, output.entity_id) is None:
                        raise ValueError("resolution candidate does not exist")
                if isinstance(output, EventExtractionResult) and output.confidence >= 0.5:
                    if output.evidence_text not in document.text:
                        raise ValueError("event evidence does not match document")
                    event = NewsEvent(
                        event_id=stable_id("evt", f"{analysis.analysis_id}:{index}"),
                        summary=output.evidence_text[:512],
                        document_ids=(document.document_id,),
                        occurred_at=output.occurred_at,
                        created_at=analysis.available_at,
                        available_at=analysis.available_at,
                        evidence_kind="model_output",
                        analysis_id=analysis.analysis_id,
                    )
                    session.add(
                        NewsEventRow(**event.model_dump(exclude={"document_ids", "entity_ids"}))
                    )
                    session.flush()
                    session.execute(
                        Base.metadata.tables["event_documents"]
                        .insert()
                        .values(
                            event_id=event.event_id,
                            revision=event.revision,
                            document_id=document.document_id,
                        )
                    )
                    stage_event(
                        session,
                        NewsEventCreatedEvent(
                            event_id=new_id("msg"),
                            occurred_at=analysis.available_at,
                            producer="aegis.intelligence",
                            correlation_id=correlation_id,
                            idempotency_key=f"{event.event_id}:{event.revision}",
                            data=dict(
                                event_id=event.event_id,
                                revision=event.revision,
                                available_at=event.available_at,
                            ),
                        ),
                    )
            stage_event(
                session,
                AnalysisCompletedEvent(
                    event_id=new_id("msg"),
                    occurred_at=analysis.available_at,
                    producer="aegis.intelligence",
                    correlation_id=correlation_id,
                    idempotency_key=analysis.analysis_id,
                    data=dict(
                        analysis_id=analysis.analysis_id,
                        document_id=document.document_id,
                        available_at=analysis.available_at,
                    ),
                ),
            )
        return analysis.analysis_id

    def sign(
        self, document_id: str, run_key: str, analysis_ids: list[str], raw: bytes, media: bytes
    ) -> str:
        ingestion = self.repository.get_ingestion(
            self.repository.get_document(document_id).ingestion_id
        )
        if self.provenance.crypto.hash(raw) != ingestion.object.sha256:
            raise ValueError("raw content integrity failure")
        with self.repository.sessions.begin() as session:
            IngestionRepository.lock(session, f"provenance:{run_key}")
            provenance_id = signature_id(run_key)
            existing = session.get(ProvenanceRow, provenance_id)
            if existing:
                return provenance_id
            document = document_value(session.get(DocumentRow, document_id))  # type: ignore[arg-type]
            now = datetime.now(UTC)
            records: list[ProvenanceRecord] = []

            def add(
                subject: str,
                content: bytes,
                inputs: tuple[str, ...],
                operation: str,
                analysis_id: str | None = None,
                identity: str | None = None,
            ) -> None:
                records.append(
                    ProvenanceRecord(
                        provenance_id=stable_id("prov", identity or f"{run_key}:{subject}"),
                        subject_id=subject,
                        input_ids=inputs,
                        operation=operation,
                        recorded_at=now,
                        content_hash=self.provenance.crypto.hash(content),
                        analysis_id=analysis_id,
                    )
                )

            add(ingestion.raw_object_id, raw, (), "raw")
            add(
                document_id,
                canonical(document.model_dump(mode="json")),
                (ingestion.raw_object_id,),
                "normalization",
                identity=f"{run_key}:document",
            )
            add(f"{document_id}:media", media, (document_id,), "media_association")
            for analysis_id in analysis_ids:
                row = session.get(AnalysisRow, analysis_id)
                if row is None or row.document_id != document_id:
                    raise ValueError("analysis lineage mismatch")
                add(
                    analysis_id,
                    canonical(from_row(row).model_dump(mode="json")),
                    (document_id,),
                    "analysis",
                    analysis_id,
                )
                add(
                    f"{analysis_id}:derived",
                    self.derived_contents(session, analysis_id),
                    (analysis_id,),
                    "derived_artifact",
                    analysis_id,
                )
            manifest = self.provenance.sign(tuple(records), key_id=self.key_id)
            # Signing and immutable manifest/record writes share the caller's transaction.
            session.add(
                SignedManifestRow(
                    manifest_hash=self.provenance.crypto.hash(
                        canonical(manifest.model_dump(mode="json"))
                    ),
                    created_at=now,
                    key_id=self.key_id,
                    manifest=manifest.model_dump(mode="json"),
                )
            )
            for value in records:
                session.add(ProvenanceRow(**value.model_dump()))
            # Availability is a fact about signing, written in the signing transaction:
            # set once on the first signed run, while last_signed_at follows every run so
            # a re-analysed document moves forward in the incremental feed.
            session.execute(
                update(DocumentRow)
                .where(DocumentRow.document_id == document_id)
                .values(
                    available_at=func.coalesce(DocumentRow.available_at, now),
                    last_signed_at=func.greatest(
                        func.coalesce(DocumentRow.last_signed_at, now), now
                    ),
                    signed_xid=current_xid(),
                )
            )
        return provenance_id

    def manifests(
        self, document_id: str, provenance_id: str | None = None
    ) -> tuple[SignedManifest, ...]:
        with self.repository.sessions() as session:
            match = {"subject_id": document_id}
            if provenance_id:
                match["provenance_id"] = provenance_id
            rows = session.scalars(
                select(SignedManifestRow)
                .where(cast(SignedManifestRow.manifest["records"], JSONB).contains([match]))
                .order_by(SignedManifestRow.created_at.desc())
            )
            values = tuple(SignedManifest.model_validate(row.manifest) for row in rows)
            if not values:
                raise LookupError("signed provenance is not available")
            return values

    def manifest(self, document_id: str, provenance_id: str | None = None) -> SignedManifest:
        return self.manifests(document_id, provenance_id)[0]

    def contents(
        self, manifest: SignedManifest, raw: bytes | None, media: bytes | None = None
    ) -> dict[str, bytes]:
        contents: dict[str, bytes] = {}
        with self.repository.sessions() as session:
            for item in manifest.records:
                stored = session.get(ProvenanceRow, item.provenance_id)
                if stored is None or record(ProvenanceRecord, stored) != item:
                    continue
                value: Any = None
                if item.operation == "raw" and raw is not None:
                    contents[item.subject_id] = raw
                elif item.operation == "media_association" and media is not None:
                    contents[item.subject_id] = media
                elif item.operation == "normalization":
                    row = session.get(DocumentRow, item.subject_id)
                    value = document_value(row) if row else None
                elif item.operation == "analysis":
                    analysis = session.get(AnalysisRow, item.subject_id)
                    value = from_row(analysis) if analysis else None
                elif item.operation == "derived_artifact" and item.analysis_id:
                    contents[item.subject_id] = self.derived_contents(session, item.analysis_id)
                if value is not None:
                    contents[item.subject_id] = canonical(value.model_dump(mode="json"))
        return contents

    def media_records(self, document_id: str) -> list[dict[str, Any]]:
        with self.repository.sessions() as session:
            rows = session.execute(
                select(MediaAssetRow, RawObjectRow)
                .join(RawObjectRow, RawObjectRow.raw_object_id == MediaAssetRow.raw_object_id)
                .join(DocumentMediaLinkRow, DocumentMediaLinkRow.media_id == MediaAssetRow.media_id)
                .where(DocumentMediaLinkRow.document_id == document_id)
                .order_by(MediaAssetRow.media_id)
            )
            return [
                {
                    "document_id": document_id,
                    "media_id": media.media_id,
                    "kind": media.kind,
                    "ingestion_id": media.ingestion_id,
                    "created_at": media.created_at.isoformat(),
                    "object": object_value(raw).model_dump(mode="json"),
                }
                for media, raw in rows
            ]

    @staticmethod
    async def read_content(storage: ObjectStorage, key: str) -> bytes | None:
        try:
            return await storage.get_object(key)
        except (FileNotFoundError, KeyError):
            return None
        except ClientError as exc:
            if exc.response["Error"]["Code"] in {"NoSuchKey", "NoSuchObject", "404"}:
                return None
            raise

    async def media_snapshot(
        self, document_id: str, storage: ObjectStorage, *, signing: bool = False
    ) -> bytes:
        records = await asyncio.to_thread(self.media_records, document_id)
        for value in records:
            content = await self.read_content(storage, value["object"]["key"])
            digest = self.provenance.crypto.hash(content) if content is not None else None
            if signing and digest != value["object"]["sha256"]:
                raise ValueError("media content integrity failure")
            value["live_sha256"] = digest
        return canonical(records)

    async def verify_document(self, document_id: str, storage: ObjectStorage) -> VerificationResult:
        manifests = await asyncio.to_thread(self.manifests, document_id)
        document = await asyncio.to_thread(self.repository.get_document, document_id)
        ingestion = await asyncio.to_thread(self.repository.get_ingestion, document.ingestion_id)
        raw = await self.read_content(storage, ingestion.object.key)
        media = await self.media_snapshot(document_id, storage)
        results = []
        covered: set[str] = set()
        for manifest in manifests:
            contents = await asyncio.to_thread(self.contents, manifest, raw, media)
            results.append(await asyncio.to_thread(self.provenance.verify, manifest, contents))
            covered.update(
                item.subject_id for item in manifest.records if item.operation == "analysis"
            )

        def unsigned() -> bool:
            with self.repository.sessions() as session:
                ids = set(
                    session.scalars(
                        select(AnalysisRow.analysis_id).where(
                            AnalysisRow.document_id == document_id
                        )
                    )
                )
                return not ids <= covered

        incomplete = await asyncio.to_thread(unsigned)
        valid = all(result.valid for result in results) and not incomplete
        return VerificationResult(
            valid=valid,
            signature_valid=all(result.signature_valid for result in results),
            chain_valid=all(result.chain_valid for result in results),
            content_verified=all(result.content_verified for result in results) and not incomplete,
            reason="verified"
            if valid
            else "unsigned_intelligence"
            if incomplete
            else "verification_failed",
        )

    @staticmethod
    def derived_contents(session: Session, analysis_id: str) -> bytes:
        mentions = [
            record(EntityMention, row).model_dump(mode="json")
            for row in session.scalars(
                select(EntityMentionRow)
                .where(EntityMentionRow.analysis_id == analysis_id)
                .order_by(EntityMentionRow.mention_id)
            )
        ]
        events = [
            event_value(session, row).model_dump(mode="json")
            for row in session.scalars(
                select(NewsEventRow)
                .where(NewsEventRow.analysis_id == analysis_id)
                .order_by(NewsEventRow.event_id, NewsEventRow.revision)
            )
        ]
        return canonical({"mentions": mentions, "events": events})
