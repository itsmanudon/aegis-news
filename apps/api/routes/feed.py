"""Incremental feed for a scheduled downstream sync."""

from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Path, Query, Request
from pydantic import AwareDatetime

from aegis.contracts.api import CursorPagination, ErrorCode, ResponseMeta, SingleResponse
from aegis.contracts.feed import (
    FeedKey,
    FeedKeysResponse,
    FeedResponse,
    FeedResponseV2,
    FeedRunsResponse,
)
from aegis.domain.ids import DocumentId
from aegis.intelligence import feed, runs
from aegis.intelligence.read_models import decode_cursor, encode_cursor
from aegis.provenance.service import SignedManifest
from aegis.security.auth import product_access
from aegis.security.persistence import SignedManifestRow
from apps.api.errors import ApiException
from apps.api.routes.ingestions import repository

# feed:read covers the bundle and nothing else, so a consumer that only syncs the feed
# holds no scope that reaches article text or the write routes.
router = APIRouter(tags=["feed"], dependencies=[product_access("feed:read")])
# Read contract v2 (N3d), mounted under /api/v2 with the same scope.
router_v2 = APIRouter(tags=["feed v2"], dependencies=[product_access("feed:read")])
Limit = Annotated[int, Query(ge=1, le=100)]
Cursor = Annotated[str | None, Query(max_length=feed.CURSOR_MAXIMUM)]
Since = Annotated[AwareDatetime | None, Query()]
Text = Annotated[str | None, Query(min_length=1, max_length=512)]
Scheme = Literal["exchange_symbol", "isin", "provider_id"] | None


def position(
    mapped: bool,
    scheme: str | None,
    venue: str | None,
    identifier: str | None,
    cursor: str | None,
    since: AwareDatetime | None,
) -> tuple[dict[str, str] | None, dict[str, object], feed.Position]:
    """The listing filter, the cursor's filters and where to start. v1 and v2 share it,
    so a cursor from either resumes the other."""
    listing = {
        key: value
        for key, value in (("scheme", scheme), ("venue", venue), ("identifier", identifier))
        if value is not None
    }
    filters: dict[str, object] = {"kind": "feed"}
    if mapped or listing:
        filters["instrument"] = listing
    if cursor is not None and since is not None:
        raise ApiException(ErrorCode.INVALID_ARGUMENT, "Give cursor or since, not both", 422)
    try:
        after = feed.decode_position(cursor, filters) if cursor is not None else feed.START
    except ValueError:
        raise ApiException(ErrorCode.INVALID_ARGUMENT, "Invalid feed cursor", 422) from None
    return (listing if (mapped or listing) else None), filters, after


@router.get("/feed/documents", response_model=FeedResponse)
def documents(
    request: Request,
    limit: Limit = 50,
    cursor: Cursor = None,
    since: Since = None,
    mapped: bool = False,
    scheme: Scheme = None,
    venue: Text = None,
    identifier: Text = None,
) -> FeedResponse:
    """Signed documents after a position, oldest first, without article text.

    Start with ``since`` or with neither parameter, then pass back ``resume_cursor``.
    It is always present, also when the page is empty, so the next sync resumes from it.

    ``mapped`` keeps only documents linked to at least one instrument. ``scheme``,
    ``venue`` and ``identifier`` narrow that to matching listings and imply ``mapped``.
    A cursor belongs to the filters it was issued with.
    """
    listing, filters, after = position(mapped, scheme, venue, identifier, cursor, since)
    bound = datetime.now(UTC)
    with repository(request).sessions() as session:
        items, more, last = feed.read(
            session,
            after,
            bound,
            limit,
            listing,
            since.astimezone(UTC) if since is not None else None,
        )
    resume = feed.encode_position(last, filters)
    return FeedResponse(
        data=tuple(items),
        as_of=bound,
        pagination=CursorPagination(has_more=more, next_cursor=resume if more else None),
        resume_cursor=resume,
        meta=ResponseMeta(request_id=request.state.request_id),
    )


@router_v2.get("/feed/documents", response_model=FeedResponseV2)
def documents_v2(
    request: Request,
    limit: Limit = 50,
    cursor: Cursor = None,
    since: Since = None,
    mapped: bool = False,
    scheme: Scheme = None,
    venue: Text = None,
    identifier: Text = None,
) -> FeedResponseV2:
    """Read contract v2: the v1 feed's documents and positions, without sentiment, with
    ``links`` (company, ISIN, relevance, novelty), ``india_event`` and ``novelty``.

    Parameters, paging and cursors are v1's; a v1 ``resume_cursor`` resumes here. The
    publisher hold applies as in v1. See docs/feed.md, "Contract v2".
    """
    listing, filters, after = position(mapped, scheme, venue, identifier, cursor, since)
    bound = datetime.now(UTC)
    with repository(request).sessions() as session:
        items, more, last = feed.read_v2(
            session,
            after,
            bound,
            limit,
            listing,
            since.astimezone(UTC) if since is not None else None,
        )
    resume = feed.encode_position(last, filters)
    return FeedResponseV2(
        data=tuple(items),
        as_of=bound,
        pagination=CursorPagination(has_more=more, next_cursor=resume if more else None),
        resume_cursor=resume,
        meta=ResponseMeta(request_id=request.state.request_id, api_version="v2"),
    )


@router_v2.get("/documents/{document_id}/runs", response_model=FeedRunsResponse)
def document_runs(
    document_id: DocumentId,
    request: Request,
    limit: Limit = 50,
    cursor: Cursor = None,
    as_of: Annotated[AwareDatetime | None, Query()] = None,
) -> FeedRunsResponse:
    """Every signed run of one document, oldest first, with the analyses each signed.

    A feed bundle is the latest run only. The last run at ``as_of`` is what the feed said
    about the document then. Without ``as_of``, now. The feed's rules hold: no article
    text, no publisher on hold, and only times for a withdrawn document.
    """
    filters = {"kind": "runs", "document_id": document_id}
    cutoff = (as_of or datetime.now(UTC)).astimezone(UTC)
    after = None
    if cursor is not None:
        try:
            # The cursor keeps the first page's cutoff, so later pages agree with it.
            cutoff, key = decode_cursor(cursor, filters, cutoff if as_of else None)
            after = runs.position(key)
        except ValueError:
            raise ApiException(ErrorCode.INVALID_ARGUMENT, "Invalid run cursor", 422) from None
    with repository(request).sessions() as session:
        try:
            values, more, withdrawal = runs.read(session, document_id, cutoff, limit, after)
        except LookupError:
            raise ApiException(
                ErrorCode.NOT_FOUND, "Document is not in the feed at this cutoff", 404
            ) from None
    last = values[-1].manifest if more else None
    return FeedRunsResponse(
        data=tuple(values),
        as_of=cutoff,
        withdrawal=withdrawal,
        pagination=CursorPagination(
            has_more=more,
            next_cursor=encode_cursor(
                cutoff, filters, [last.signed_at.astimezone(UTC).isoformat(), last.manifest_hash]
            )
            if last
            else None,
        ),
        meta=ResponseMeta(request_id=request.state.request_id, api_version="v2"),
    )


@router.get("/feed/manifests/{manifest_hash}", response_model=SingleResponse[SignedManifest])
def manifest(
    request: Request, manifest_hash: Annotated[str, Path(pattern="^[0-9a-f]{64}$")]
) -> SingleResponse[SignedManifest]:
    """One signed manifest, as listed in a bundle's ``manifests``.

    It holds records of ids and SHA-256 hashes only, the chain hashes, the key id and the
    signature, so a consumer can check a bundle without trusting the transport. See
    aegis.provenance.consumer for the procedure.
    """
    with repository(request).sessions() as session:
        row = session.get(SignedManifestRow, manifest_hash)
    if row is None:
        raise ApiException(ErrorCode.NOT_FOUND, "Manifest not found", 404)
    return SingleResponse(
        data=SignedManifest.model_validate(row.manifest),
        meta=ResponseMeta(request_id=request.state.request_id),
    )


@router.get("/feed/keys", response_model=FeedKeysResponse)
def keys(request: Request) -> FeedKeysResponse:
    """The public key manifests are signed with. Pin it; a new key id means a rotation."""
    key_id = request.app.state.settings.provenance_key_id
    published = getattr(request.app.state.provenance.crypto.keys, "published", None)
    pem = published(key_id) if published else None
    return FeedKeysResponse(
        data=(FeedKey(key_id=key_id, algorithm="Ed25519", public_key_pem=pem),) if pem else (),
        meta=ResponseMeta(request_id=request.state.request_id),
    )
