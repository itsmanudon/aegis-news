"""The company an exchange filing is about, read from the collector's evidence."""

import re
from dataclasses import dataclass
from datetime import date
from typing import Any, cast

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.orm import Session

from aegis.domain.models import NewsDocument
from aegis.entities.registry import INDIAN_VENUES
from aegis.entities.validity import PREFERENCE, valid_on
from aegis.intelligence.linking import BodyMention, Subject
from aegis.intelligence.resolution import match_keys
from aegis.persistence.models import AssetMappingRow, DocumentRow, EntityNameRow, IngestionRow
from aegis.providers.persistence import ProviderArticleRow, ProviderEvidenceRow


@dataclass(frozen=True)
class LinkingContext:
    document: NewsDocument
    subject: Subject | None
    headline: list[tuple[str, int]]
    body: list[BodyMention]
    isins: dict[str, str]
    filing: bool = False
    # Headline entities named only by a short name that starts another company's.
    namesakes: frozenset[str] = frozenset()


def article_of(session: Session, document_id: str) -> ColumnElement[bool]:
    """Which ``provider_articles`` row a document was made from.

    ``document_id`` is written on that row only after the document's workflow has ended, so
    the first analysis finds the row by the request it was submitted with: the source and
    idempotency key, which are unique among ingestions. Only rows without a document are
    looked up that way. A row that has one belongs to that document alone.
    """
    linked = ProviderArticleRow.document_id == document_id
    submission = session.execute(
        select(IngestionRow.source_id, IngestionRow.idempotency_key)
        .join(DocumentRow, DocumentRow.ingestion_id == IngestionRow.ingestion_id)
        .where(DocumentRow.document_id == document_id)
    ).one_or_none()
    if submission is None:
        return linked
    return or_(
        linked,
        and_(
            ProviderArticleRow.document_id.is_(None),
            ProviderArticleRow.source_id == submission.source_id,
            ProviderArticleRow.request["idempotency_key"].as_string() == submission.idempotency_key,
        ),
    )


def filing_of(session: Session, document_id: str) -> dict[str, Any] | None:
    """The filing metadata N1's collectors stored for this document, if it is a filing."""
    metadata: dict[str, Any]
    for metadata in session.scalars(
        select(ProviderEvidenceRow.metadata_value)
        .join(ProviderArticleRow, ProviderArticleRow.article_id == ProviderEvidenceRow.article_id)
        .where(article_of(session, document_id))
        .order_by(ProviderEvidenceRow.acquired_at, ProviderEvidenceRow.evidence_key)
    ):
        filing: Any = metadata.get("filing")
        if isinstance(filing, dict):
            return cast(dict[str, Any], filing)
    return None


# prepare() in the provider store starts every idempotency key with "live:<provider>:".
FILING_KEYS = {"live:nse_filings:": "XNSE", "live:bse_filings:": "XBOM"}


def filing_venue(idempotency_key: str) -> str | None:
    """The exchange whose feed the ingestion came from, or None.

    Unlike ``filing_of`` it needs no ``provider_articles`` link, which the daily job writes
    only when the document's workflow has finished.
    """
    for prefix, venue in FILING_KEYS.items():
        if idempotency_key.startswith(prefix):
            return venue
    return None


def is_filing(session: Session, document_id: str) -> bool:
    """Whether a document is an exchange filing, also when its metadata was not found."""
    key = session.scalar(
        select(IngestionRow.idempotency_key)
        .join(DocumentRow, DocumentRow.ingestion_id == IngestionRow.ingestion_id)
        .where(DocumentRow.document_id == document_id)
    )
    return filing_venue(key or "") is not None or filing_of(session, document_id) is not None


# Fewer companies than this listed on NSE or BSE means the Indian company list is not
# loaded: the full one has about 6,000, and data/instruments/stockviz.json has 54.
COMPANY_LIST = 1000


def indian_companies(session: Session) -> int:
    """Stored companies with an open NSE or BSE listing."""
    return (
        session.scalar(
            select(func.count(AssetMappingRow.entity_id.distinct())).where(
                AssetMappingRow.scheme == "exchange_symbol",
                AssetMappingRow.venue.in_(INDIAN_VENUES),
                AssetMappingRow.valid_to.is_(None),
            )
        )
        or 0
    )


def company_list_loaded(session: Session) -> bool:
    """Until it is, no name identifies a filing's company: "Pfizer" is Pfizer Inc.'s alone
    only because Pfizer Limited is not stored. So filings are left unlinked."""
    return indian_companies(session) >= COMPANY_LIST


# Abbreviations BSE writes in company names ("Bharat Petroleum Corpn Ltd"). Only
# unambiguous ones: each stands for one word in every listed name that uses it.
ABBREVIATIONS = {
    "corpn": "corporation",
    "inds": "industries",
    "engg": "engineering",
    "mfg": "manufacturing",
    "intl": "international",
}


def company_keys(company: str) -> set[str]:
    """Match keys of a filing's company name, as written and with abbreviations expanded."""
    words = re.findall(r"\w+", company)
    expanded = " ".join(ABBREVIATIONS.get(word.casefold(), word) for word in words)
    return set(match_keys(company)) | set(match_keys(expanded))


def listed(session: Session, venue: str, identifier: str, day: date | None) -> set[str]:
    """The company that held a listing on ``day``, or holds it now without one."""
    return set(
        session.scalars(
            select(AssetMappingRow.entity_id)
            .where(
                AssetMappingRow.scheme == "exchange_symbol",
                AssetMappingRow.venue == venue,
                AssetMappingRow.identifier == identifier,
                AssetMappingRow.valid_to.is_(None) if day is None else valid_on(day),
            )
            .order_by(*PREFERENCE)
            .limit(1)
        )
    )


def filing_subject(
    session: Session, filing: dict[str, Any] | None, day: date | None = None
) -> Subject | None:
    """Scrip code first (exact), then the company name, then the NSE symbol as a hint.

    Codes and symbols are read as they stood on ``day``, the filing's own.

    A name owned by several entities is settled by the symbol only when the symbol names
    one of them; otherwise the filing stays unlinked rather than guessed.
    """
    if not filing:
        return None
    code = filing.get("scrip_code")
    if code:
        found = listed(session, "XBOM", str(code), day)
        if len(found) == 1:
            return Subject(found.pop(), "scrip_code")
    symbol = filing.get("symbol")
    by_symbol = listed(session, "XNSE", str(symbol), day) if symbol else set()
    company = filing.get("company")
    keys = company_keys(str(company)) if company else set()
    by_name = (
        set(session.scalars(select(EntityNameRow.entity_id).where(EntityNameRow.key.in_(keys))))
        if keys
        else set()
    )
    if len(by_name) == 1:
        return Subject(by_name.pop(), "company_name")
    if by_name:
        both = by_name & by_symbol
        return Subject(both.pop(), "symbol") if len(both) == 1 else None
    if len(by_symbol) == 1:
        return Subject(by_symbol.pop(), "symbol")
    return None
