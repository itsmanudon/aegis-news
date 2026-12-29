"""Feed collectors for Indian sources (N1), on recorded feed fixtures. No network."""

import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from aegis.providers.feeds import (
    FeedFile,
    FeedHttp,
    FeedProvider,
    clean,
    feed_time,
    fields,
    load_feeds,
    parse_items,
)
from aegis.providers.models import FeedOutcome, FetchOptions
from aegis.providers.service import ProviderRunner
from aegis.providers.transport import ProviderError
from aegis.settings import Settings
from tests.unit.test_provider_service import Gateway, MemoryStage

FIXTURES = Path(__file__).parents[1] / "fixtures" / "feeds"
FEED_FILE = Path(__file__).parents[2] / "data" / "feeds" / "india.json"
NSE = {
    "https://nsearchives.nseindia.com/content/RSS/Online_announcements.xml": "nse_announcements",
    "https://nsearchives.nseindia.com/content/RSS/Financial_Results.xml": "nse_financial_results",
    "https://nsearchives.nseindia.com/content/RSS/Board_Meetings.xml": "nse_board_meetings",
    "https://nsearchives.nseindia.com/content/RSS/Corporate_action.xml": "nse_corporate_actions",
    "https://nsearchives.nseindia.com/content/RSS/Insider_Trading.xml": "nse_insider_trading",
    "https://www.bseindia.com/data/xml/announcements.xml": "bse_announcements",
}


def fixture(name: str) -> bytes:
    return (FIXTURES / (name + ".xml")).read_bytes()


def feed_file(**changes) -> FeedFile:
    value = json.loads(FEED_FILE.read_text())
    for feed in value["feeds"]:
        feed.update(changes.get(feed["id"], {}))
    return FeedFile.model_validate(value)


class Validators:
    """FeedState in memory: what the store keeps between runs."""

    def __init__(self):
        self.values = {}
        self.statuses = []

    def feed_validators(self, url):
        return self.values.get(url, (None, None))

    def feed_checked(self, url, status, etag, last_modified):
        self.statuses.append((url, status))
        if status == 200:
            self.values[url] = (etag, last_modified)


class Server:
    """Serves the fixtures, honours If-None-Match, and records every request."""

    def __init__(self, bodies=None, statuses=None, robots=None):
        self.bodies = bodies or {url: fixture(name) for url, name in NSE.items()}
        self.bodies.setdefault(
            "https://markets.example.in/feed.rss", fixture("publisher_headlines")
        )
        self.statuses = statuses or {}
        self.robots = robots or {}
        self.requests = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.requests.append((url, dict(request.headers)))
        if url.endswith("/robots.txt"):
            host = request.url.host
            if host in self.robots:
                return httpx.Response(
                    200, text=self.robots[host], headers={"content-type": "text/plain"}
                )
            return httpx.Response(404, text="<html>missing</html>")
        if url in self.statuses:
            return httpx.Response(self.statuses[url])
        tag = '"v1-' + str(len(self.bodies[url])) + '"'
        if request.headers.get("if-none-match") == tag:
            return httpx.Response(304)
        return httpx.Response(
            200,
            content=self.bodies[url],
            headers={"content-type": "application/xml", "etag": tag},
        )

    def feeds(self):
        return [u for u, _ in self.requests if not u.endswith("/robots.txt")]


def provider(name, server, feeds=None, state=None, per_feed=50, **options):
    feeds = feeds or feed_file()
    client = httpx.AsyncClient(transport=httpx.MockTransport(server))
    http = FeedHttp(client, feeds, state or Validators())
    return FeedProvider(name, feeds, http, per_feed, **options), client


def test_feed_file_is_valid_and_mint_is_off():
    feeds = load_feeds(FEED_FILE)
    assert {f.id for f in feeds.enabled("nse_filings")} == {
        "nse-announcements",
        "nse-financial-results",
        "nse-board-meetings",
        "nse-corporate-actions",
        "nse-insider-trading",
    }
    assert [f.id for f in feeds.enabled("bse_filings")] == ["bse-announcements"]
    assert "mint-markets" not in {f.id for f in feeds.enabled("rss")}
    assert all(f.url.startswith("https://") for f in feeds.feeds)


def test_feed_file_rejects_plain_http_and_query_keys():
    value = json.loads(FEED_FILE.read_text())
    value["feeds"][0]["url"] = "http://nsearchives.nseindia.com/content/RSS/x.xml"
    with pytest.raises(ValueError):
        FeedFile.model_validate(value)
    value["feeds"][0]["url"] = "https://example.in/rss?apikey=1"
    with pytest.raises(ValueError):
        FeedFile.model_validate(value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        # Exchange times are India Standard Time, UTC+05:30.
        ("11-Dec-2026 14:56:47", datetime(2026, 12, 11, 9, 26, 47, tzinfo=UTC)),
        ("02-May-2026 16:46", datetime(2026, 5, 2, 11, 16, tzinfo=UTC)),
        ("11-Dec-2026 00:00:07", datetime(2026, 12, 10, 18, 30, 7, tzinfo=UTC)),
        ("Thu, 10 Dec 2026 18:45:00 +0530", datetime(2026, 12, 10, 13, 15, tzinfo=UTC)),
        ("Fri, 11 Dec 2026 14:57:42 GMT", datetime(2026, 12, 11, 14, 57, 42, tzinfo=UTC)),
        ("2026-12-10T10:15:00Z", datetime(2026, 12, 10, 10, 15, tzinfo=UTC)),
        ("2026-12-10 15:45:00", datetime(2026, 12, 10, 10, 15, tzinfo=UTC)),
        ("next Tuesday", None),
        ("", None),
    ],
)
def test_feed_times_convert_ist_to_utc(value, expected):
    assert feed_time(value) == expected


def test_nse_description_fields():
    lead, values = fields(
        "X Limited has informed the Exchange about buyback |SUBJECT: Post Buyback Public"
        " Announcement"
    )
    assert lead == "X Limited has informed the Exchange about buyback"
    assert values == {"SUBJECT": "Post Buyback Public Announcement"}
    lead, values = fields("Board Meeting Intimation |Meeting Date: 16-Dec-2026")
    assert (lead, values) == ("Board Meeting Intimation", {"MEETING DATE": "16-Dec-2026"})
    lead, values = fields("RELATING TO:First Quarter |PERIOD ENDED: 30-Jun-2024")
    assert lead == "" and values["RELATING TO"] == "First Quarter"


def test_clean_drops_markup_and_trims():
    assert clean("<p><img src='x'/>Up 6% &amp; more</p>") == "Up 6% & more"
    assert clean("&lt;b&gt;bold&lt;/b&gt; text") == "bold text"
    assert len(clean("word " * 400, 50)) == 50


async def test_nse_filings_parse_with_symbol_category_and_utc_time():
    server = Server()
    adapter, client = provider("nse_filings", server)
    async with client:
        batch = await adapter.fetch("ignored", 1)
    assert batch.error is None
    assert [f.feed for f in batch.feeds] == [
        "nse-announcements",
        "nse-financial-results",
        "nse-board-meetings",
        "nse-corporate-actions",
        "nse-insider-trading",
    ]
    assert sum(f.kept for f in batch.feeds) == len(batch.records) == 11
    first = batch.records[0]
    assert first.title == (
        "Medi Assist Healthcare Services Limited: Post Buyback Public Announcement"
    )
    assert first.filing is not None
    assert first.filing.venue == "XNSE"
    assert first.filing.symbol == "MEDIASSIST"
    assert first.filing.category == "Post Buyback Public Announcement"
    assert first.provider_category == ("NSE Announcements", "Post Buyback Public Announcement")
    assert first.published_at == datetime(2026, 12, 11, 9, 26, 47, tzinfo=UTC)
    assert first.article_url and first.article_url.endswith(".pdf")
    by_feed = {r.filing.feed: r for r in batch.records if r.filing}
    action = by_feed["nse-corporate-actions"]
    assert action.filing is not None and action.filing.company == "Patanjali Foods Limited"
    assert action.title.startswith("Patanjali Foods Limited: INTERIM DIVIDEND - RS 1.25")
    assert action.title.endswith("(ex-date 11-Dec-2026)")
    results = by_feed["nse-financial-results"]
    assert results.title.startswith("Gammon India Limited: Financial results")
    assert results.filing is not None and results.filing.category == "Financial Results"
    meetings = [r for r in batch.records if r.filing and r.filing.feed == "nse-board-meetings"]
    assert meetings[0].title == (
        "HDB Financial Services Limited: Board Meeting Intimation (meeting 16-Dec-2026)"
    )
    assert meetings[1].title.startswith("Mason Infratech Limited: Board Meeting to be held on")
    assert {m.filing.category for m in meetings if m.filing} == {"Board Meeting"}
    # One GET per feed, and robots.txt once for the host.
    assert len(server.feeds()) == 5
    assert sum(u.endswith("/robots.txt") for u, _ in server.requests) == 1
    assert batch.requests == 6


async def test_filings_on_a_shared_listing_page_stay_distinct():
    server = Server()
    adapter, client = provider("nse_filings", server)
    async with client:
        batch = await adapter.fetch("ignored", 1)
    results = [r for r in batch.records if r.filing and r.filing.feed == "nse-financial-results"]
    # Both results items link to the same NSE listing page and name the same company.
    assert len({r.article_url for r in results}) == 1
    assert len({r.aliases()[0] for r in results}) == 2
    assert all(len(r.aliases()) == 1 for r in results)


async def test_bse_announcements_carry_scrip_code():
    server = Server()
    adapter, client = provider("bse_filings", server)
    async with client:
        batch = await adapter.fetch("ignored", 1)
    assert len(batch.records) == 3
    first = batch.records[0]
    assert first.title == "Mukka Proteins Ltd: Schedule of Analyst/Institutional Investor Meet"
    assert first.filing is not None
    assert (first.filing.venue, first.filing.scrip_code, first.filing.company) == (
        "XBOM",
        "544135",
        "Mukka Proteins Ltd",
    )
    assert first.provider_item_id and first.provider_item_id.startswith("XBOM:https://")
    assert first.provider_item_id.endswith(".pdf#544135")
    assert first.published_at == datetime(2026, 12, 11, 9, 25, 1, tzinfo=UTC)
    assert all(len(r.title) <= 512 for r in batch.records)


async def test_publisher_rss_keeps_headline_summary_link_time_and_skips_malformed():
    feeds = feed_file()
    value = feeds.model_dump()
    value["feeds"] = [
        {
            "id": "synthetic-markets",
            "provider": "rss",
            "kind": "headlines",
            "url": "https://markets.example.in/feed.rss",
            "label": "Synthetic Markets",
            "publisher": "Synthetic Markets",
            "publisher_url": "https://markets.example.in",
        }
    ]
    feeds = FeedFile.model_validate(value)
    server = Server()
    adapter, client = provider("rss", server, feeds)
    async with client:
        batch = await adapter.fetch("ignored", 1)
    assert batch.skipped == 1  # the blank headline
    assert batch.feeds[0].items == 3 and batch.feeds[0].kept == 2
    first = batch.records[0]
    assert first.title == "Atlas Motors shares jump 6% after & strong December sales"
    assert first.description == (
        "Atlas Motors reported a 14% rise in December volumes, led by utility vehicles."
    )
    assert first.body is None and first.image_url is None
    assert first.published_at == datetime(2026, 12, 10, 13, 15, tzinfo=UTC)
    assert first.provider_category == ("Synthetic Markets", "Markets", "Stocks")
    assert first.filing is None
    assert server.feeds() == ["https://markets.example.in/feed.rss"]


BSE_URL = "https://www.bseindia.com/data/xml/announcements.xml"
NAV_ITEM = (
    "<item><title>Fund {n} - Growth (90{n:05d})</title>"
    "<link>https://www.bseindia.com/xml-data/corpfiling/AttachLive/nav.pdf</link>"
    "<scripcode>90{n:05d}</scripcode><description>MF NAV as on 10-12-2026</description>"
    "<pubDate>11-Dec-2026 11:39:58</pubDate></item>"
)


def full_bse_feed(copies: int, navs: int) -> bytes:
    """The recorded BSE items repeated under new attachment links, then NAV notices: the
    order the real feed has, with the notices last."""
    recorded = fixture("bse_announcements").decode("utf-8-sig")
    start, end = recorded.index("<item>"), recorded.index("</channel>")
    items = recorded[start:end]
    body = "".join(items.replace("AttachLive/", f"AttachLive/{n}-") for n in range(copies))
    body += "".join(NAV_ITEM.format(n=n) for n in range(navs))
    return (recorded[:start] + body + recorded[end:]).encode()


async def test_a_full_exchange_feed_keeps_every_item_not_excluded():
    # The size of the live feed of 11 Dec 2026: 7,215 items, about 4,200 of them NAV notices.
    server = Server(bodies={BSE_URL: full_bse_feed(copies=1005, navs=4200)})
    adapter, client = provider("bse_filings", server)
    async with client:
        batch = await adapter.fetch("ignored", 1)
    feed = batch.feeds[0]
    assert (feed.items, feed.kept, feed.excluded) == (7215, 3015, 4200)
    assert (feed.skipped, feed.dropped, feed.coverage) == (0, 0, 1.0)
    assert len({r.aliases()[0] for r in batch.records}) == 3015


async def test_the_safety_cap_counts_what_it_drops_and_not_the_exclusions_after_it():
    server = Server(bodies={BSE_URL: full_bse_feed(copies=2, navs=4)})
    adapter, client = provider("bse_filings", server, filing_cap=4)
    async with client:
        batch = await adapter.fetch("ignored", 1)
    feed = batch.feeds[0]
    assert (feed.items, feed.kept, feed.dropped, feed.excluded) == (10, 4, 2, 4)
    assert feed.coverage == round(4 / 6, 4)


async def test_the_per_feed_limit_caps_publisher_headlines_only():
    feeds = FeedFile.model_validate(
        {
            "user_agent": "AegisNews/0.1 (tests)",
            "feeds": [
                {
                    "id": "synthetic-markets",
                    "provider": "rss",
                    "kind": "headlines",
                    "url": "https://markets.example.in/feed.rss",
                    "label": "Synthetic Markets",
                    "publisher": "Synthetic Markets",
                    "publisher_url": "https://markets.example.in",
                }
            ],
        }
    )
    adapter, client = provider("rss", Server(), feeds, per_feed=1)
    async with client:
        batch = await adapter.fetch("ignored", 1)
    assert len(batch.records) == 1
    # Three items: one kept, one over the limit, one blank headline.
    feed = batch.feeds[0]
    assert (feed.kept, feed.dropped, feed.skipped) == (1, 1, 1)
    assert feed.coverage == round(1 / 3, 4)
    adapter, client = provider("nse_filings", Server(), per_feed=1)
    async with client:
        batch = await adapter.fetch("ignored", 1)
    assert len(batch.records) == 11 and {f.coverage for f in batch.feeds} == {1.0}


def test_coverage_leaves_out_exclusions_and_is_unknown_when_nothing_was_read():
    def coverage(**values):
        return FeedOutcome(feed="f", **values).coverage

    assert coverage(status=200, items=10, kept=4, excluded=5, skipped=1) == 0.8
    assert coverage(status=200, items=5, excluded=5) == 1.0
    assert coverage(status=200) == 1.0
    assert coverage(status=304) is None
    assert coverage(status=200, error="invalid_xml") is None
    assert coverage(error="robots_disallowed") is None


async def test_filings_past_the_analysis_budget_are_stored_and_deferred():
    adapter, client = provider("nse_filings", Server())
    stage, gateway = MemoryStage(), Gateway()
    runner = ProviderRunner(Settings(_env_file=None), stage, filing_budget=4)
    async with client:
        report = await runner.execute(
            ["nse_filings"], FetchOptions(query="india feeds"), gateway, {"nse_filings": adapter}
        )
    outcome = report.outcomes[0]
    assert outcome.status == "submitted" and outcome.fetched == 11
    assert (outcome.submitted, len(outcome.workflow_ids)) == (4, 4)
    submitted = [row for row in stage.rows.values() if row.workflow_id]
    assert len(submitted) == 4 and outcome.deferred == len(stage.rows) - 4
    assert len([p for p, _ in gateway.posts if p == "/api/v1/ingestions"]) == 4
    assert runner.filing_budget == 0
    # The budget is for filings: other providers are never deferred.
    assert runner.may_submit("rss") and runner.may_submit("newsdata")


async def test_second_run_is_conditional_and_unchanged_feeds_send_nothing():
    server, state = Server(), Validators()
    adapter, client = provider("nse_filings", server, state=state)
    async with client:
        await adapter.fetch("ignored", 1)
    again, client = provider("nse_filings", server, state=state)
    async with client:
        batch = await again.fetch("ignored", 1)
    assert batch.records == ()
    assert [f.status for f in batch.feeds] == [304] * 5
    second = [h for u, h in server.requests[6:] if not u.endswith("/robots.txt")]
    assert all("if-none-match" in h for h in second)
    assert all(h["user-agent"].startswith("AegisNews/") for _, h in server.requests)


@pytest.mark.parametrize(("status", "code"), [(403, "permission_or_quota"), (429, "rate_or_quota")])
async def test_refusal_stops_the_provider_for_the_run(status, code):
    board = "https://nsearchives.nseindia.com/content/RSS/Board_Meetings.xml"
    server = Server(statuses={board: status})
    adapter, client = provider("nse_filings", server)
    async with client:
        batch = await adapter.fetch("ignored", 1)
    assert batch.error == code
    # Announcements and results were read before the refusal; nothing is polled after it.
    assert [f.error for f in batch.feeds] == [
        None,
        None,
        code,
        "not_polled_after_refusal",
        "not_polled_after_refusal",
    ]
    assert len(server.feeds()) == 3
    assert len(batch.records) == 5


async def test_runner_marks_a_refused_feed_provider_for_the_day_but_keeps_items():
    board = "https://nsearchives.nseindia.com/content/RSS/Board_Meetings.xml"
    adapter, client = provider("nse_filings", Server(statuses={board: 429}))
    stage = MemoryStage()
    async with client:
        report = await ProviderRunner(Settings(), stage).execute(
            ["nse_filings"], FetchOptions(query="india feeds"), Gateway(), {"nse_filings": adapter}
        )
    outcome = report.outcomes[0]
    assert (outcome.status, outcome.error) == ("failed", "rate_or_quota")
    assert outcome.submitted == 5 and len(outcome.feeds) == 5
    assert stage.used["nse_filings"][1] is True


async def test_robots_disallow_skips_the_feed():
    robots = {"nsearchives.nseindia.com": "User-agent: *\nDisallow: /content/RSS/Insider"}
    server = Server(robots=robots)
    adapter, client = provider("nse_filings", server)
    async with client:
        batch = await adapter.fetch("ignored", 1)
    assert batch.feeds[-1].error == "robots_disallowed"
    assert batch.error is None
    assert len(server.feeds()) == 4


async def test_malformed_feed_and_dtd_are_rejected_without_stopping_others():
    bodies = {url: fixture(name) for url, name in NSE.items()}
    bodies["https://nsearchives.nseindia.com/content/RSS/Financial_Results.xml"] = b"<rss><chan"
    bodies["https://nsearchives.nseindia.com/content/RSS/Board_Meetings.xml"] = (
        b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "b">]><rss><channel/></rss>'
    )
    adapter, client = provider("nse_filings", Server(bodies=bodies))
    async with client:
        batch = await adapter.fetch("ignored", 1)
    errors = {f.feed: f.error for f in batch.feeds}
    assert errors["nse-financial-results"] == "invalid_xml"
    assert errors["nse-board-meetings"] == "xml_declarations_not_permitted"
    assert errors["nse-announcements"] is None
    assert batch.error is None and len(batch.records) == 7


async def test_malformed_items_are_skipped():
    body = fixture("nse_announcements").replace(
        b"<pubDate>11-Dec-2026 14:56:47</pubDate>", b"<pubDate>sometime</pubDate>"
    )
    url = "https://nsearchives.nseindia.com/content/RSS/Online_announcements.xml"
    bodies = {u: fixture(n) for u, n in NSE.items()} | {url: body}
    adapter, client = provider("nse_filings", Server(bodies=bodies))
    async with client:
        batch = await adapter.fetch("ignored", 1)
    assert batch.feeds[0].skipped == 1 and batch.feeds[0].kept == 2
    assert batch.feeds[0].coverage == round(2 / 3, 4)
    assert batch.skipped == 1


async def test_only_listed_urls_are_requested():
    feeds = feed_file()
    async with httpx.AsyncClient(transport=httpx.MockTransport(Server())) as client:
        http = FeedHttp(client, feeds, Validators())
        with pytest.raises(ProviderError) as refused:
            await http.get("https://www.nseindia.com/api/corporate-announcements")
        assert refused.value.code == "endpoint_not_allowed"
        with pytest.raises(ProviderError) as disabled:
            await http.get("https://www.livemint.com/rss/markets")
        assert disabled.value.code == "endpoint_not_allowed"


def test_rss_items_parse():
    items = parse_items(fixture("bse_announcements"))
    assert items[0].extra["scripcode"] == "544135"
    with pytest.raises(ProviderError):
        parse_items(b"<feed xmlns='http://www.w3.org/2005/Atom'></feed>")


async def test_bse_scrips_sharing_one_attachment_stay_distinct_and_nav_is_excluded():
    nav = (
        "<item><title>Fund {n} - Growth (90121{n}0)</title>"
        "<link>https://www.bseindia.com/xml-data/corpfiling/AttachLive/nav.pdf</link>"
        "<scripcode>90121{n}0</scripcode><description>MF NAV as on 10-12-2026</description>"
        "<pubDate>11-Dec-2026 11:39:58</pubDate></item>"
    )
    body = fixture("bse_announcements").replace(
        b"</channel>", "".join(nav.format(n=n) for n in (1, 2)).encode() + b"</channel>"
    )
    url = "https://www.bseindia.com/data/xml/announcements.xml"
    adapter, client = provider("bse_filings", Server(bodies={url: body}))
    async with client:
        batch = await adapter.fetch("ignored", 1)
    assert batch.feeds[0].excluded == 2 and batch.feeds[0].kept == 3
    unfiltered = feed_file(**{"bse-announcements": {"exclude": []}})
    adapter, client = provider("bse_filings", Server(bodies={url: body}), unfiltered)
    async with client:
        batch = await adapter.fetch("ignored", 1)
    funds = [r for r in batch.records if r.filing and r.filing.scrip_code in {"9012110", "9012120"}]
    assert len(funds) == 2 and len({r.aliases()[0] for r in funds}) == 2


def test_daily_job_switch_is_off_by_default_and_bounded():
    settings = Settings()
    assert settings.job_india_enabled is False
    assert settings.job_india_feed_file == Path("data/feeds/india.json")
    for bad in (0, 1001):
        with pytest.raises(ValueError):
            Settings(job_india_limit=bad)
    assert settings.job_coverage_strict is False
    for bad in (0, 20001):
        with pytest.raises(ValueError):
            Settings(job_india_analysis_limit=bad)
    with pytest.raises(ValueError):
        Settings(job_india_enabled=True, job_india_providers=[])


async def test_daily_job_polls_nothing_when_off_and_reports_an_unreadable_feed_file(tmp_path):
    from aegis.jobs.daily import india_feeds

    off = await india_feeds(Settings(), None, None, None, None)  # type: ignore[arg-type]
    assert off == (None, None)
    missing = Settings(job_india_enabled=True, job_india_feed_file=tmp_path / "none.json")
    run, error = await india_feeds(missing, None, None, None, None)  # type: ignore[arg-type]
    assert run is None and error == "FileNotFoundError"


def test_feed_providers_are_not_on_the_manual_route():
    from aegis.providers.models import FEED_PROVIDERS, NAMES

    assert not set(FEED_PROVIDERS) & set(NAMES)


async def test_untrusted_feed_times_stay_unknown_but_raw_text_is_kept():
    adapter, client = provider("nse_filings", Server())
    async with client:
        batch = await adapter.fetch("ignored", 1)
    actions = [r for r in batch.records if r.filing and r.filing.feed == "nse-corporate-actions"]
    assert actions and all(r.published_at is None for r in actions)
    assert all(r.filing and r.filing.exchange_time == "11-Dec-2026 12:12:12" for r in actions)
    others = [r for r in batch.records if r.filing and r.filing.feed != "nse-corporate-actions"]
    assert all(r.published_at is not None for r in others)


# Publisher feeds whose terms the owner has confirmed (board item O7). None so far: add one
# here only together with that confirmation, when it is turned on in the feed file.
CLEARED: set[str] = set()
EXCHANGE_HOSTS = {"nsearchives.nseindia.com", "www.bseindia.com"}


async def polled_by_the_job(monkeypatch, **changes) -> tuple[set[str], list[str]]:
    """The feed URLs the daily job requests with these settings, and the collectors it ran."""
    from aegis.jobs import daily

    server = Server()
    for feed in load_feeds(FEED_FILE).feeds:
        server.bodies.setdefault(feed.url, fixture("publisher_headlines"))
    monkeypatch.setattr(
        daily,
        "make_feed_client",
        lambda: httpx.AsyncClient(transport=httpx.MockTransport(server)),
    )
    settings = Settings(_env_file=None, job_india_enabled=True, **changes)
    run, error = await daily.india_feeds(
        settings,
        ProviderRunner(settings, MemoryStage()),
        Validators(),  # type: ignore[arg-type]
        Gateway(),  # type: ignore[arg-type]
        None,
    )
    assert run is not None and error is None
    return set(server.feeds()), [outcome.provider for outcome in run.outcomes]


async def test_switching_india_on_polls_the_exchanges_and_no_uncleared_publisher(monkeypatch):
    feeds = load_feeds(FEED_FILE).feeds
    uncleared = {f.id: f.url for f in feeds if f.kind == "headlines" and f.id not in CLEARED}
    assert {"et-markets", "business-standard-markets", "businessline-markets"} <= set(uncleared)
    # Off in the file itself, so no other caller of the collectors polls them either.
    assert not {f.id for f in feeds if f.enabled} & set(uncleared)

    polled, collectors = await polled_by_the_job(monkeypatch)
    assert polled == set(NSE) and collectors == ["nse_filings", "bse_filings"]
    assert {httpx.URL(url).host for url in polled} == EXCHANGE_HOSTS
    # Asking for the publisher collector alone turns no feed on.
    polled, _ = await polled_by_the_job(monkeypatch, job_india_providers=["rss"])
    assert polled == set()


async def test_a_publisher_feed_is_polled_only_when_named(monkeypatch):
    polled, collectors = await polled_by_the_job(
        monkeypatch, job_india_publisher_feeds=["businessline-markets"]
    )
    assert polled - set(NSE) == {"https://www.thehindubusinessline.com/markets/feeder/default.rss"}
    assert collectors == ["nse_filings", "bse_filings", "rss"]


@pytest.mark.parametrize("name", ["et-market", "bse-announcements"])
async def test_a_name_that_is_no_publisher_feed_is_reported_and_nothing_is_polled(name):
    from aegis.jobs.daily import india_feeds

    settings = Settings(_env_file=None, job_india_enabled=True, job_india_publisher_feeds=[name])
    run, error = await india_feeds(settings, None, None, None, None)  # type: ignore[arg-type]
    assert run is None and error == "ValueError"
