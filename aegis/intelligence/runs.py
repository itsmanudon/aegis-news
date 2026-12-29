"""Every signed run of one document (issue #13): what the feed said, and from when.

The feed's bundle describes the latest signed run only. Earlier runs were never lost: each
run adds its own analyses and one signed manifest naming them, and database triggers refuse
to change or delete either. This reads them back, oldest first, with the feed's rules: no
article text, no publisher on hold, nothing but times for a withdrawn document.
"""

from datetime import datetime

from pydantic import TypeAdapter
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from aegis.contracts.feed import FeedManifest, FeedRun, FeedWithdrawal
from aegis.domain.models import AnalysisResult, Sha256
from aegis.intelligence import hold
from aegis.intelligence.feed import entity_names
from aegis.intelligence.persistence import from_row
from aegis.intelligence.signals import (
    V2_ANALYSES,
    feed_kind,
    link_entity_ids,
    signals,
    stored_types,
)
from aegis.persistence.models import AnalysisRow, DocumentRow, IngestionRow, SourceRow

# When a run was signed, then its manifest hash.
Position = tuple[datetime, str]


def position(key: list[object]) -> Position:
    """A cursor's key, checked. Raises ``ValueError`` when it is not one."""
    if len(key) != 2 or not isinstance(key[0], str):
        raise ValueError("invalid run cursor key")
    signed_at = datetime.fromisoformat(key[0])
    if signed_at.tzinfo is None:
        raise ValueError("invalid run cursor time")
    return signed_at, TypeAdapter(Sha256).validate_python(key[1])


def read(
    session: Session, document_id: str, cutoff: datetime, limit: int, after: Position | None
) -> tuple[list[FeedRun], bool, FeedWithdrawal | None]:
    """Up to ``limit`` runs signed at or before ``cutoff``, whether more exist, and the
    document's withdrawal.

    Raises ``LookupError`` when the feed holds no such document at ``cutoff``: unknown,
    not signed by then, or from a publisher on hold.
    """
    document = session.scalar(
        select(DocumentRow)
        .join(IngestionRow, IngestionRow.ingestion_id == DocumentRow.ingestion_id)
        .join(SourceRow, SourceRow.source_id == DocumentRow.source_id)
        .where(
            DocumentRow.document_id == document_id,
            DocumentRow.available_at <= cutoff,
            hold.published(),
        )
    )
    if document is None:
        raise LookupError("document is not in the feed at this cutoff")
    signed = (
        session.execute(
            text(
                """
                SELECT s.manifest_hash, s.key_id, s.created_at,
                       s.manifest->'records' AS records
                FROM signed_manifests s
                WHERE s.created_at BETWEEN :first AND :last AND s.created_at <= :cutoff
                  AND (s.created_at, s.manifest_hash) > (:after_time, :after_hash)
                  AND EXISTS (
                    SELECT 1 FROM jsonb_array_elements(s.manifest->'records') r
                    WHERE r->>'operation' = 'normalization' AND r->>'subject_id' = :id
                  )
                ORDER BY s.created_at, s.manifest_hash
                LIMIT :limit
                """
            ),
            {
                "id": document_id,
                # AnalysisPipeline.sign stamps the document with its runs' times, so
                # every run lies between the two and the scan stays short.
                "first": document.available_at,
                "last": document.last_signed_at,
                "cutoff": cutoff,
                "after_time": after[0] if after else document.available_at,
                "after_hash": after[1] if after else "",
                "limit": limit + 1,
            },
        )
        .mappings()
        .all()
    )
    more = len(signed) > limit
    signed = signed[:limit]
    withdrawal = (
        FeedWithdrawal(withdrawn_at=document.withdrawn_at, reason=document.withdrawal_reason)
        if document.withdrawn_at and document.withdrawal_reason
        else None
    )
    members = [
        {r["subject_id"] for r in run["records"] if r["operation"] == "analysis"} for run in signed
    ]
    analyses: list[AnalysisResult] = []
    if withdrawal is None and any(members):
        analyses = [
            value
            for value in map(
                from_row,
                session.scalars(
                    select(AnalysisRow)
                    .where(
                        AnalysisRow.document_id == document_id,
                        AnalysisRow.analysis_id.in_(set().union(*members)),
                        AnalysisRow.analysis_type.in_(stored_types(V2_ANALYSES)),
                    )
                    .order_by(AnalysisRow.available_at, AnalysisRow.analysis_id)
                ),
            )
            if feed_kind(value) in V2_ANALYSES
        ]
    names = entity_names(session, link_entity_ids(analyses))
    runs = []
    for run, ids in zip(signed, members, strict=True):
        own = tuple(value for value in analyses if value.analysis_id in ids)
        links, india_event, novelty = signals(own, names)
        runs.append(
            FeedRun(
                manifest=FeedManifest(
                    manifest_hash=run["manifest_hash"],
                    key_id=run["key_id"],
                    signed_at=run["created_at"],
                ),
                analyses=own,
                links=links,
                india_event=india_event,
                novelty=novelty,
            )
        )
    return runs, more, withdrawal
