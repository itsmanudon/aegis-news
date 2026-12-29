"""The company an exchange filing is about, read from the collector's evidence."""

import re
from dataclasses import dataclass
from datetime import date
from typing import Any, cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from aegis.domain.models import NewsDocument
from aegis.entities.validity import PREFERENCE, valid_on
from aegis.intelligence.linking import BodyMention, Subject
from aegis.intelligence.resolution import match_keys
from aegis.persistence.models import AssetMappingRow, EntityNameRow
from aegis.providers.persistence import ProviderArticleRow, ProviderEvidenceRow


@dataclass(frozen=True)
class LinkingContext:
    document: NewsDocument
    subject: Subject | None
    headline: list[tuple[str, int]]
    body: list[BodyMention]
    isins: dict[str, str]


def filing_of(session: Session, document_id: str) -> dict[str, Any] | None:
    """The filing metadata N1's collectors stored for this document, if it is a filing."""
    metadata: dict[str, Any]
    for metadata in session.scalars(
        select(ProviderEvidenceRow.metadata_value)
        .join(ProviderArticleRow, ProviderArticleRow.article_id == ProviderEvidenceRow.article_id)
        .where(ProviderArticleRow.document_id == document_id)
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
