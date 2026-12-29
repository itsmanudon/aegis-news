"""Normalized acquisition metadata, separate from canonical intelligence contracts."""

import hashlib
import ipaddress
import re
import unicodedata
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, computed_field, field_validator

from aegis.normalization.article import Article

# Providers the manual API route and fetch-all reach: documented search APIs.
KeyedProviderName = Literal["newsdata", "gnews", "newsapi", "gdelt", "youtube"]
NAMES: tuple[KeyedProviderName, ...] = ("newsdata", "gnews", "newsapi", "gdelt", "youtube")
# Feed collectors (Indian sources, board task N1): exchange filings and publisher RSS.
# Driven by a feed file, keyless, and run only by the daily job.
FeedProviderName = Literal["nse_filings", "bse_filings", "rss"]
FEED_PROVIDERS: tuple[FeedProviderName, ...] = ("nse_filings", "bse_filings", "rss")
# Exchange feeds: every filing is kept, so a shortfall is a loss, not a choice.
FILING_PROVIDERS: tuple[FeedProviderName, ...] = ("nse_filings", "bse_filings")
ProviderName = Literal[
    "newsdata", "gnews", "newsapi", "gdelt", "youtube", "nse_filings", "bse_filings", "rss"
]
# Providers that need no API key.
KEYLESS: frozenset[str] = frozenset({"gdelt", *FEED_PROVIDERS})


def safe_url(value: object, *, https_only: bool = True) -> str | None:
    if not isinstance(value, str) or len(value) > 4096:
        return None
    try:
        parts = urlsplit(value)
        host = (parts.hostname or "").lower()
        if (
            parts.scheme not in ({"https"} if https_only else {"http", "https"})
            or parts.username
            or parts.password
            or parts.port not in {None, 80, 443}
            or not host
            or "." not in host
            or host.endswith((".local", ".localhost", ".internal"))
            or any(ord(c) < 33 for c in value)
            or any(
                k.lower() in {"apikey", "api_key", "access_token", "key", "token"}
                for k, _ in parse_qsl(parts.query)
            )
        ):
            return None
        try:
            if not ipaddress.ip_address(host).is_global:
                return None
        except ValueError:
            if re.fullmatch(r"[0-9.]+", host):
                return None
        return urlunsplit((parts.scheme, parts.netloc, parts.path, parts.query, ""))
    except ValueError:
        return None


def canonical_url(value: str) -> str:
    parts = urlsplit(value)
    query = sorted(
        (k, v)
        for k, v in parse_qsl(parts.query)
        if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid"}
    )
    return urlunsplit(
        (parts.scheme.lower(), parts.netloc.lower(), parts.path or "/", urlencode(query), "")
    )


def hash_value(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class Filing(BaseModel):
    """What an exchange says about one filing. Acquisition metadata, not an AI label."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    venue: Literal["XNSE", "XBOM"]
    feed: str = Field(min_length=1, max_length=64)
    category: str = Field(min_length=1, max_length=256)
    company: str = Field(min_length=1, max_length=512)
    # NSE symbol, taken from the attachment's file name when it has one
    # ("TITAN_10122026235956_..."): best-effort and unverified; N2 links by company name.
    symbol: str | None = Field(default=None, max_length=64)
    # BSE's own scrip code: six digits for equities, seven for mutual fund schemes.
    scrip_code: str | None = Field(default=None, pattern=r"^[0-9]{6,7}$")
    # The exchange's own timestamp text, as the feed wrote it (IST, no zone).
    exchange_time: str | None = Field(default=None, max_length=64)


class ExternalNewsRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    provider: ProviderName
    provider_item_id: str | None = Field(default=None, max_length=512)
    publisher_name: str | None = Field(default=None, max_length=512)
    publisher_url: str | None = None
    article_url: str | None = None
    title: str = Field(min_length=1, max_length=512)
    description: str | None = Field(default=None, max_length=65536)
    body: str | None = Field(default=None, max_length=131072)
    language: str | None = None
    published_at: AwareDatetime | None = None
    author: str | None = Field(default=None, max_length=512)
    image_url: str | None = None
    video_url: str | None = None
    provider_category: tuple[str, ...] = ()
    discovered_at: AwareDatetime | None = None
    filing: Filing | None = None

    @field_validator("article_url", "publisher_url", "image_url", "video_url")
    @classmethod
    def public_reference(cls, value: str | None) -> str | None:
        return safe_url(value, https_only=False) if value else None

    @field_validator("title")
    @classmethod
    def meaningful(cls, value: str) -> str:
        value = value.strip()
        if not value or "\x00" in value:
            raise ValueError("invalid headline")
        return value

    def aliases(self) -> list[str]:
        values = []
        if self.provider_item_id:
            values.append("item:" + self.provider + ":" + hash_value(self.provider_item_id))
        if self.filing and self.provider_item_id:
            # A filing's identity is the exchange's own. Its link can be a shared listing
            # page and its headline repeats ("X Limited: General Updates"), so neither
            # may merge two filings.
            return values
        if self.article_url:
            values.append("url:" + hash_value(canonical_url(self.article_url)))
        headline = " ".join(
            re.findall(r"\w+", unicodedata.normalize("NFKC", self.title).casefold())
        )
        # Exact normalized headline, not fuzzy clustering. Generic/short headlines
        # must not merge unrelated articles across publishers.
        if len(headline) >= 10:
            values.append("headline:" + hash_value(headline))
        if not values:
            values.append("item:" + self.provider + ":" + hash_value(self.title))
        return values

    def article(self) -> Article:
        text = self.body or self.description or self.title
        return Article(
            title=self.title, text=text, language=self.language, published_at=self.published_at
        )


class YouTubeReference(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    video_id: str = Field(pattern=r"^[A-Za-z0-9_-]{11}$")
    title: str = Field(min_length=1, max_length=512)
    channel_id: str = Field(min_length=1, max_length=128)
    channel_title: str = Field(max_length=512)
    published_at: AwareDatetime | None = None
    thumbnail_url: str | None = None
    youtube_url: str
    last_refreshed_at: AwareDatetime = Field(default_factory=lambda: datetime.now(UTC))
    expires_at: AwareDatetime


class FeedOutcome(BaseModel):
    """One feed's poll in a run: HTTP status (304 means unchanged), items read and kept.

    ``items`` is ``kept`` + ``excluded`` (the feed file leaves them out on purpose) +
    ``skipped`` (malformed) + ``dropped`` (over the feed's limit).
    """

    feed: str
    status: int | None = None
    items: int = 0
    kept: int = 0
    skipped: int = 0
    excluded: int = 0
    dropped: int = 0
    error: str | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def coverage(self) -> float | None:
        """Share of the items meant to be kept that were. None when no items were read."""
        if self.status != 200 or self.error:
            return None
        wanted = self.items - self.excluded
        return round(self.kept / wanted, 4) if wanted else 1.0


class FetchBatch(BaseModel):
    records: tuple[ExternalNewsRecord, ...] = ()
    videos: tuple[YouTubeReference, ...] = ()
    skipped: int = 0
    requests: int = 0
    # Feed collectors: per-feed results, and a refusal (403/429) that stopped the run
    # after the records above were read.
    feeds: tuple[FeedOutcome, ...] = ()
    error: str | None = None


class FetchOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(default="technology", min_length=2, max_length=100)
    limit: int = Field(default=3, ge=1, le=30)
    country: Literal["in", "us"] | None = None
    retry_failed: bool = False


class ProviderStatus(BaseModel):
    provider: KeyedProviderName
    enabled: bool
    mode: str = "manual local development"


class ProviderOutcome(BaseModel):
    provider: ProviderName
    status: Literal["submitted", "disabled", "failed"]
    fetched: int = 0
    submitted: int = 0
    duplicates: int = 0
    skipped: int = 0
    # Stored, but left for a later run to analyse (the run's analysis limit was reached).
    deferred: int = 0
    images: int = 0
    videos: int = 0
    requests: int = 0
    error: str | None = None
    workflow_ids: tuple[str, ...] = ()
    feeds: tuple[FeedOutcome, ...] = ()


class ProviderRun(BaseModel):
    run_id: str
    created_at: AwareDatetime
    completed_at: AwareDatetime | None = None
    status: Literal["running", "submitted", "interrupted"]
    outcomes: tuple[ProviderOutcome, ...] = ()
    workflow_statuses: dict[str, str] = {}


class ArticleEvidence(BaseModel):
    provider: ProviderName
    provider_item_id: str | None = None
    publisher_name: str | None = None
    article_url: str | None = None
    author: str | None = None
    image_url: str | None = None
    video_url: str | None = None
    acquired_at: AwareDatetime
    content_kind: Literal["provider excerpt", "headline only"]


class ProviderArticleView(BaseModel):
    article_id: str
    acquired_at: AwareDatetime
    document_id: str | None = None
    title: str
    source_id: str
    published_at: AwareDatetime | None = None
    workflow_id: str | None = None
    evidence: tuple[ArticleEvidence, ...] = ()
