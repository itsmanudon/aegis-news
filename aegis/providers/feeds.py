"""Feed collectors for Indian sources: exchange filings (NSE, BSE) and publisher RSS.

Board task N1. The feed file (`data/feeds/india.json`) lists every URL; nothing else is
ever requested except each feed host's robots.txt. A collector keeps what the feed itself
says: headline, the feed's short summary, link, times and category. It never opens the
linked filing, PDF or article and never downloads media.

Politeness: one GET per enabled feed per run, a descriptive User-Agent, conditional
requests with the ETag and Last-Modified the feed sent last time, robots rules checked
once per host per run, no redirects, and on 403 or 429 the collector stops for this run
(the runner then marks the provider refused for the day).
"""

import hashlib
import html
import json
import re
import xml.etree.ElementTree as ET
from collections.abc import Callable, Collection
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Literal, Protocol
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser
from zoneinfo import ZoneInfo

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from aegis.providers.models import (
    FILING_PROVIDERS,
    ExternalNewsRecord,
    FeedOutcome,
    FeedProviderName,
    FetchBatch,
    Filing,
    safe_url,
)
from aegis.providers.transport import ProviderError

IST = ZoneInfo("Asia/Kolkata")
MAX_FEED_BYTES = 8 * 1024 * 1024  # BSE's announcements feed is about 2.3 MB
SUMMARY_CHARS = 600
# Exchange feeds are kept whole. This only stops a runaway feed: BSE's, the largest seen,
# held 7,215 items (11 Dec 2026). Items over it are reported as dropped.
FILING_CAP = 20_000
FeedKind = Literal[
    "announcements",
    "board_meetings",
    "financial_results",
    "corporate_actions",
    "insider_trading",
    "bse_announcements",
    "headlines",
]


class FeedSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,47}$")
    provider: FeedProviderName
    kind: FeedKind
    url: str
    label: str = Field(min_length=1, max_length=128)
    publisher: str = Field(min_length=1, max_length=256)
    publisher_url: str
    enabled: bool = True
    # Case-insensitive substrings: an item whose headline or exchange category contains
    # one is not kept (mutual fund NAV notices, for example). Counted as excluded.
    exclude: tuple[str, ...] = ()
    # False when the feed's item times cannot be read reliably. NSE corporate actions
    # stamp every item with the feed's build hour on a 12-hour clock and the month in
    # the minutes field ("06:12:08" for an 18:01 build in December; N1a,
    # docs/india-sources.md): published_at stays unknown and the exchange's own text is
    # kept in the filing's exchange_time.
    trust_times: bool = True
    note: str = ""

    @field_validator("url", "publisher_url")
    @classmethod
    def https(cls, value: str) -> str:
        checked = safe_url(value)
        if checked is None or urlsplit(checked).query:
            raise ValueError("feed URLs must be public HTTPS without query strings")
        return checked


class FeedFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    user_agent: str = Field(min_length=8, max_length=200)
    feeds: tuple[FeedSpec, ...]

    @field_validator("feeds")
    @classmethod
    def unique(cls, value: tuple[FeedSpec, ...]) -> tuple[FeedSpec, ...]:
        if len({f.id for f in value}) != len(value) or len({f.url for f in value}) != len(value):
            raise ValueError("feed ids and URLs must be unique")
        return value

    def turn_on(self, ids: Collection[str]) -> "FeedFile":
        """These publisher feeds on as well. Any other id is refused, so a typo is seen."""
        unknown = set(ids) - {f.id for f in self.feeds if f.provider == "rss"}
        if unknown:
            raise ValueError("not publisher feeds: " + ", ".join(sorted(unknown)))
        feeds = (f.model_copy(update={"enabled": f.enabled or f.id in ids}) for f in self.feeds)
        return self.model_copy(update={"feeds": tuple(feeds)})

    def enabled(self, provider: str) -> tuple[FeedSpec, ...]:
        return tuple(f for f in self.feeds if f.provider == provider and f.enabled)


def load_feeds(path: Path) -> FeedFile:
    return FeedFile.model_validate(json.loads(path.read_text(encoding="utf-8")))


class FeedState(Protocol):
    def feed_validators(self, url: str) -> tuple[str | None, str | None]: ...

    def feed_checked(
        self, url: str, status: int, etag: str | None, last_modified: str | None
    ) -> None: ...


@dataclass(frozen=True)
class FeedResponse:
    status: int  # 200 or 304
    body: bytes | None


REFUSALS = {403: "permission_or_quota", 429: "rate_or_quota"}


class FeedHttp:
    """GET only the feed file's URLs and their hosts' robots.txt, once each per run."""

    def __init__(self, client: httpx.AsyncClient, feeds: FeedFile, state: FeedState) -> None:
        self.client, self.state = client, state
        self.headers = {
            "User-Agent": feeds.user_agent,
            "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.1",
        }
        self.allowed = {f.url for f in feeds.feeds if f.enabled}
        self.robots: dict[str, RobotFileParser | None] = {}
        self.fetched: set[str] = set()
        self.requests = 0

    async def permitted(self, url: str) -> bool:
        """robots.txt for the URL's host (RFC 9309): 4xx allows all, 5xx or no answer none."""
        host = urlsplit(url).netloc
        if host not in self.robots:
            self.requests += 1
            rules: RobotFileParser | None = RobotFileParser()
            try:
                response = await self.client.get(
                    "https://" + host + "/robots.txt", headers=self.headers, follow_redirects=False
                )
            except httpx.HTTPError:
                rules = None
            else:
                plain = response.headers.get("content-type", "").lower().startswith("text/plain")
                if response.status_code >= 500:
                    rules = None
                elif response.status_code == 200 and plain and rules is not None:
                    rules.parse(response.text[:500_000].splitlines())
                elif rules is not None:
                    # 4xx, or a site that answers robots.txt with its HTML home page:
                    # no robots rules are published.
                    rules.parse([])
            self.robots[host] = rules
        rules = self.robots[host]
        return rules is not None and rules.can_fetch(self.headers["User-Agent"], url)

    async def get(self, url: str) -> FeedResponse:
        if url not in self.allowed:
            raise ProviderError("endpoint_not_allowed")
        if url in self.fetched:
            raise ProviderError("feed_already_polled")
        if not await self.permitted(url):
            raise ProviderError("robots_disallowed")
        self.fetched.add(url)
        etag, modified = self.state.feed_validators(url)
        headers = dict(self.headers)
        if etag:
            headers["If-None-Match"] = etag
        if modified:
            headers["If-Modified-Since"] = modified
        self.requests += 1
        try:
            async with self.client.stream(
                "GET", url, headers=headers, follow_redirects=False
            ) as response:
                status = response.status_code
                if status == 304:
                    self.state.feed_checked(url, 304, None, None)
                    return FeedResponse(304, None)
                if status in REFUSALS:
                    self.state.feed_checked(url, status, None, None)
                    raise ProviderError(REFUSALS[status])
                if status != 200:
                    self.state.feed_checked(url, status, None, None)
                    raise ProviderError("http_" + str(status))
                kind = response.headers.get("content-type", "").lower()
                if not any(t in kind for t in ("xml", "rss", "atom", "text/plain")):
                    raise ProviderError("not_a_feed")
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_FEED_BYTES:
                        raise ProviderError("response_too_large")
                self.state.feed_checked(
                    url, 200, response.headers.get("etag"), response.headers.get("last-modified")
                )
                return FeedResponse(200, bytes(body))
        except httpx.HTTPError:
            raise ProviderError("transport_unavailable") from None


class PlainText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def clean(value: str | None, limit: int = 512) -> str:
    """Feed text as plain, single-spaced text: entities decoded, markup dropped."""
    if not value:
        return ""
    # Summaries often carry escaped HTML ("&lt;p&gt;"): decode once, then drop the tags.
    parser = PlainText()
    parser.feed(html.unescape(value))
    parser.close()
    text = " ".join("".join(parser.parts).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


EXCHANGE_FORMATS = ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M", "%d-%b-%Y")


def feed_time(value: str | None) -> datetime | None:
    """A feed timestamp in UTC. Times without a zone are India Standard Time.

    NSE and BSE write "11-Dec-2026 14:56:47" in IST; publishers write RFC 822 or ISO 8601.
    """
    value = (value or "").strip()
    if not value:
        return None
    for pattern in EXCHANGE_FORMATS:
        try:
            return datetime.strptime(value, pattern).replace(tzinfo=IST).astimezone(UTC)
        except ValueError:
            continue
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=IST)
    return parsed.astimezone(UTC)


@dataclass(frozen=True)
class Item:
    title: str
    link: str
    description: str
    published: str
    guid: str
    categories: tuple[str, ...]
    extra: dict[str, str]


def parse_items(content: bytes) -> list[Item]:
    """RSS 2.0 items. Rejects DTDs and entity declarations outright."""
    decoded = content.decode("utf-8-sig", errors="replace")
    head = decoded.upper()
    if "<!DOCTYPE" in head or "<!ENTITY" in head:
        raise ProviderError("xml_declarations_not_permitted")
    try:
        root = ET.fromstring(decoded)
    except ET.ParseError:
        raise ProviderError("invalid_xml") from None
    if root.tag != "rss" or root.find("channel") is None:
        raise ProviderError("not_rss")
    items = []
    for node in root.findall("./channel/item"):
        known = {"title", "link", "description", "pubDate", "guid", "category"}
        items.append(
            Item(
                title=node.findtext("title") or "",
                link=(node.findtext("link") or "").strip(),
                description=node.findtext("description") or "",
                published=node.findtext("pubDate")
                or node.findtext("{http://purl.org/dc/elements/1.1/}date")
                or "",
                guid=(node.findtext("guid") or "").strip(),
                categories=tuple(
                    c for c in (clean(x.text, 128) for x in node.findall("category")[:8]) if c
                ),
                extra={
                    child.tag: (child.text or "").strip()
                    for child in node
                    if isinstance(child.tag, str) and child.tag not in known
                },
            )
        )
    return items


def fields(description: str) -> tuple[str, dict[str, str]]:
    """Split NSE's "lead |KEY:value |Key: value" descriptions into the lead and a mapping.

    After the first "|" every "key: value" part is a field. The first part is a field only
    when its key is upper case ("RELATING TO:First Quarter"); otherwise it is the lead
    ("X has informed the Exchange about ...").
    """
    lead, values = "", dict[str, str]()
    for index, part in enumerate(p.strip() for p in description.split("|")):
        key, colon, value = part.partition(":")
        key = " ".join(key.split())
        is_field = colon and 0 < len(key) <= 40 and value.strip()
        if is_field and (index > 0 or key == key.upper()):
            values.setdefault(key.upper(), value.strip())
        elif index == 0:
            lead = part
        else:
            lead = (lead + " " + part).strip()
    return lead, values


NSE_SYMBOL = re.compile(r"/corporate/([A-Z0-9&-]{1,20})_\d{14}_")
INFORMED = re.compile(r"has informed the Exchange (?:about|regarding|that)\s+(.+)", re.I)


def sentence(value: str) -> str:
    value = value.strip().rstrip(".")
    return value[:1].upper() + value[1:] if value else value


def nse_headline(kind: str, company: str, lead: str, values: dict[str, str]) -> tuple[str, str]:
    """(headline, exchange category) for one NSE item."""
    if kind == "announcements":
        found = INFORMED.search(lead)
        about = sentence(found.group(1)) if found else sentence(lead)
        category = values.get("SUBJECT") or "Announcement"
        return f"{company}: {about or category}", category
    if kind == "board_meetings":
        found = INFORMED.search(lead)
        purpose = sentence(found.group(1) if found else lead) or "Board meeting"
        date = values.get("MEETING DATE")
        suffix = f" (meeting {date})" if date and date not in purpose else ""
        # The purpose is free text; the category is the feed's, for N2 to map.
        return f"{company}: {purpose}{suffix}", "Board Meeting"
    if kind == "financial_results":
        period = values.get("RELATING TO")
        ended = values.get("PERIOD ENDED")
        detail = ", ".join(
            p
            for p in (
                period,
                f"period ended {ended}" if ended else None,
                values.get("AUDITED/UNAUDITED"),
            )
            if p
        )
        return f"{company}: Financial results" + (
            f", {detail}" if detail else ""
        ), "Financial Results"
    if kind == "corporate_actions":
        purpose = values.get("PURPOSE") or "Corporate action"
        return f"{company}: {purpose}", purpose
    if kind == "insider_trading":
        security = values.get("TYPE OF SECURITY")
        return f"{company}: Insider trading disclosure" + (
            f" ({security})" if security else ""
        ), "Insider Trading"
    raise ValueError("unknown NSE feed kind")


def identity(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


def nse_record(feed: FeedSpec, item: Item) -> ExternalNewsRecord:
    title = clean(item.title)
    ex_date = re.search(r"\s+-\s+Ex-Date:\s*(\S+)\s*$", title)
    company = title[: ex_date.start()].strip() if ex_date else title
    if not company:
        raise ValueError("filing without a company")
    lead, values = fields(clean(item.description, 4000))
    if ex_date:
        values.setdefault("EX-DATE", ex_date.group(1))
    headline, category = nse_headline(feed.kind, company, lead, values)
    if ex_date:
        headline += f" (ex-date {ex_date.group(1)})"
    symbol = NSE_SYMBOL.search(item.link)
    published = feed_time(item.published)
    if published is None:
        raise ValueError("filing without the exchange's time")
    if not feed.trust_times:
        published = None
    return ExternalNewsRecord(
        provider="nse_filings",
        provider_item_id="XNSE:"
        + (item.guid or identity(feed.id, item.link, title, item.description, item.published)),
        publisher_name=feed.publisher,
        publisher_url=feed.publisher_url,
        article_url=item.link or None,
        title=clean(headline),
        description=clean(item.description, SUMMARY_CHARS) or None,
        language="en",
        published_at=published,
        provider_category=(feed.label, category) if category != feed.label else (feed.label,),
        filing=Filing(
            venue="XNSE",
            feed=feed.id,
            category=category[:256],
            company=company,
            symbol=symbol.group(1) if symbol else None,
            exchange_time=item.published.strip()[:64] or None,
        ),
    )


BSE_TITLE = re.compile(r"^(.*?)\s*\((\d{6})\)\s*$")


def bse_record(feed: FeedSpec, item: Item) -> ExternalNewsRecord:
    title = clean(item.title)
    found = BSE_TITLE.match(title)
    company = (found.group(1) if found else title).strip()
    code = item.extra.get("scripcode") or (found.group(2) if found else None)
    if not company:
        raise ValueError("filing without a company")
    subject = sentence(clean(item.description, 400))
    published = feed_time(item.published)
    if published is None:
        raise ValueError("filing without the exchange's time")
    if not feed.trust_times:
        published = None
    return ExternalNewsRecord(
        provider="bse_filings",
        # One BSE attachment can serve many scrips (a fund house's NAV file), so the
        # scrip code is part of the identity.
        provider_item_id="XBOM:"
        + (
            item.guid
            or (item.link + "#" + (code or "") if item.link else "")
            or identity(feed.id, title, item.description, item.published)
        ),
        publisher_name=feed.publisher,
        publisher_url=feed.publisher_url,
        article_url=item.link or None,
        title=clean(f"{company}: {subject}" if subject else company),
        description=clean(item.description, SUMMARY_CHARS) or None,
        language="en",
        published_at=published,
        provider_category=(feed.label,),
        filing=Filing(
            venue="XBOM",
            feed=feed.id,
            category=feed.label,
            company=company,
            scrip_code=code if code and re.fullmatch(r"[0-9]{6,7}", code) else None,
            exchange_time=item.published.strip()[:64] or None,
        ),
    )


def headline_record(feed: FeedSpec, item: Item) -> ExternalNewsRecord:
    return ExternalNewsRecord(
        provider="rss",
        provider_item_id=item.guid or item.link or None,
        publisher_name=feed.publisher,
        publisher_url=feed.publisher_url,
        article_url=item.link or None,
        title=clean(item.title),
        description=clean(item.description, SUMMARY_CHARS) or None,
        body=None,
        language="en",
        published_at=feed_time(item.published) if feed.trust_times else None,
        provider_category=(feed.label, *item.categories)[:8],
    )


NORMALIZERS: dict[str, Callable[[FeedSpec, Item], ExternalNewsRecord]] = {
    "nse_filings": nse_record,
    "bse_filings": bse_record,
    "rss": headline_record,
}


class FeedProvider:
    """One provider's enabled feeds, polled once each. Satisfies the runner's Acquisition."""

    def __init__(
        self,
        name: FeedProviderName,
        feeds: FeedFile,
        http: FeedHttp,
        per_feed: int,
        filing_cap: int = FILING_CAP,
    ) -> None:
        if not 1 <= per_feed <= 1000:
            raise ValueError("per-feed limit must be 1..1000")
        self.name, self.feeds, self.http = name, feeds.enabled(name), http
        # per_feed is for publisher headlines; exchange filings have only the safety cap.
        self.limit = filing_cap if name in FILING_PROVIDERS else per_feed

    async def fetch(self, query: str, limit: int, country: str | None = None) -> FetchBatch:
        # The query, limit and country of keyed providers do not apply: the feed file
        # chooses what is read, and self.limit caps each feed.
        records: list[ExternalNewsRecord] = []
        outcomes: list[FeedOutcome] = []
        skipped = 0
        start = self.http.requests
        error: str | None = None
        for feed in self.feeds:
            if error:
                outcomes.append(FeedOutcome(feed=feed.id, error="not_polled_after_refusal"))
                continue
            try:
                response = await self.http.get(feed.url)
            except ProviderError as exc:
                outcomes.append(FeedOutcome(feed=feed.id, error=exc.code))
                if exc.code in REFUSALS.values():
                    # Refused: back off, and poll none of this provider's feeds again
                    # in this run.
                    error = exc.code
                continue
            if response.body is None:
                outcomes.append(FeedOutcome(feed=feed.id, status=response.status))
                continue
            try:
                items = parse_items(response.body)
            except ProviderError as exc:
                outcomes.append(FeedOutcome(feed=feed.id, status=200, error=exc.code))
                continue
            kept = bad = excluded = dropped = 0
            patterns = tuple(p.casefold() for p in feed.exclude)
            for item in items:
                try:
                    record = NORMALIZERS[self.name](feed, item)
                except (ValidationError, ValueError):
                    bad += 1
                    continue
                label = " ".join((record.title, *record.provider_category)).casefold()
                if any(p in label for p in patterns):
                    excluded += 1
                    continue
                if kept >= self.limit:
                    # Read on: exclusions past the limit must not count as lost.
                    dropped += 1
                    continue
                records.append(record)
                kept += 1
            skipped += bad
            outcomes.append(
                FeedOutcome(
                    feed=feed.id,
                    status=200,
                    items=len(items),
                    kept=kept,
                    skipped=bad,
                    excluded=excluded,
                    dropped=dropped,
                )
            )
        return FetchBatch(
            records=tuple(records),
            skipped=skipped,
            requests=self.http.requests - start,
            feeds=tuple(outcomes),
            error=error,
        )


def make_feed_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=httpx.Timeout(30, connect=10),
        limits=httpx.Limits(max_connections=2, max_keepalive_connections=2),
        follow_redirects=False,
        trust_env=False,
    )
