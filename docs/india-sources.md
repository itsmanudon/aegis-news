# Indian sources: exchange filings and business headlines

Board task N1 (stockviz-platform `docs/news-n1-handover.md`), 11 Dec 2026. Aegis reads
NSE and BSE filing feeds and Indian business RSS feeds, and keeps what each feed itself
says. Design and reasons: stockviz-platform `docs/news-nlp-design-2026-12-11.md`.

## What is read, and what never is

- **Only the URLs in [`data/feeds/india.json`](../data/feeds/india.json)**, plus each feed
  host's `robots.txt`. `FeedHttp` refuses any other URL, a disabled feed, and a second
  poll of the same feed in one run.
- **Kept:** the headline, the feed's own short summary (plain text, at most 600
  characters), the link, the feed's time, and its category. Filings also keep the
  exchange (`XNSE` or `XBOM`), the feed, the exchange's category, the company name, the
  NSE symbol or BSE scrip code when the item gives one, and the exchange's raw time text.
  This sits in the article's provider evidence as `filing` and `provider_category`:
  acquisition metadata, not an AI label. N2 maps the exchange categories to event types.
- **All of it:** every filing the feed file does not exclude is stored. Publisher feeds
  keep the first `AEGIS_JOB_INDIA_LIMIT` headlines. How a full day is analysed, and how
  the job reports what it lost: [daily-job.md](daily-job.md), "Feed coverage" and "Filing
  volume".
- **Never:** the linked filing, PDF, XBRL file or article page, and no media. No article
  bodies are stored (`ExternalNewsRecord.body` is always empty for these feeds).
- No keys, no paid APIs. Kite data never goes into Aegis.

## Politeness

| Rule | How |
| --- | --- |
| One request per feed per run | `FeedHttp` polls each URL once; no retries |
| Descriptive User-Agent | `user_agent` in the feed file |
| HTTP caching | The ETag and Last-Modified of the last 200 are stored per URL (`feed_state` table, migration `feed_state_0001`) and sent back; a 304 reads nothing |
| robots.txt | Fetched once per host per run (RFC 9309: 4xx means no rules, 5xx or no answer means none allowed); a disallowed feed is skipped as `robots_disallowed` |
| Back off | 403 or 429 stops that provider's remaining feeds for the run, keeps what was already read, and marks the provider refused for the day (`provider_daily_usage`) |
| No workarounds | No redirects followed, no cookies, no browser session. A feed that refuses plain requests stays refused |

## The feeds

Checked on 11 Dec 2026 with one plain request each (a discovery probe), then one live run
of the job (below).

| Feed | Provider | Status | Notes |
| --- | --- | --- | --- |
| NSE Announcements (`Online_announcements.xml`) | `nse_filings` | On | About 770–900 items covering roughly the last day. Plain requests accepted; `nsearchives.nseindia.com/robots.txt` is 404. Sends ETag and Last-Modified. "Declaration of NAV" items (mutual funds, over half the feed) are excluded |
| NSE Financial Results (`Financial_Results.xml`) | `nse_filings` | On | Items link to NSE's listing page, not the filing; identity is a hash of the item |
| NSE Board Meetings (`Board_Meetings.xml`) | `nse_filings` | On | Category is "Board Meeting"; the purpose is in the headline |
| NSE Corporate Actions (`Corporate_action.xml`) | `nse_filings` | On, times not trusted | Item times are not item times. N1a (11 Dec, three reads, feed `lastBuildDate` is a 24-hour IST clock): build 12:01:17 → items 12:12:12; build 15:01:15 → 03:12:10; build 18:01:13 → 06:12:08. Every item in a read carries the same `pubDate`: the build hour on a 12-hour clock, then the month (12) where the minutes belong, then seconds that match nothing. So the field says only the date and roughly when the feed was rebuilt. `published_at` stays unknown; the raw text is in `filing.exchange_time`. Readings: `~/aegis-data/n1a/` |
| NSE Insider Trading (`Insider_Trading.xml`) | `nse_filings` | On | Repeats items: 20 items, 12 distinct. Dedup keeps one |
| BSE Corporate Announcements (`data/xml/announcements.xml`) | `bse_filings` | On | Plain requests accepted. About 2.3 MB and 7,200 items; every item carries the scrip code, none a category. No ETag (Cache-Control max-age 60), so every poll reads it whole. About 4,200 items are mutual fund NAV notices (seven-digit codes, many sharing one PDF); excluded |
| Economic Times Markets | `rss` | Off, terms not confirmed | robots.txt allows the feed. Times Group terms allow personal, non-commercial use; the RSS terms page was not read. Also held out of the feed (`docs/feed.md`) |
| Business Standard Markets | `rss` | Off, terms not confirmed | robots.txt allows the feed; terms page not read. Also held out of the feed |
| The Hindu BusinessLine Markets | `rss` | Off, terms not confirmed | robots.txt allows the feed; terms page not read. Also held out of the feed |
| Moneycontrol Market Reports | `rss` | Off | robots.txt allows `/rss/`. No live Moneycontrol feed exists: on 11 Dec `latestnews.xml` (newest 23 Apr 2024), `buzzingstocks.xml` (Apr 2024) and `MCtopnews.xml` (2016) were all frozen. Third-party "Moneycontrol RSS" services scrape the pages, which our rules forbid. Leave off |
| Mint Markets | `rss` | Off | A summary of the HT Media terms says they cover Mint's RSS feeds and prohibit automated crawling. Enable only after the owner reads the terms |

Publisher terms pages were not fetched: the rule is feeds and exchange lists only. Each
"terms page not read" above is for the owner to confirm before production use.

**No publisher feed is polled by default** (29 Dec 2026). Until then
`AEGIS_JOB_INDIA_ENABLED=true` alone polled The Economic Times, Business Standard and
BusinessLine, whose terms the owner has not confirmed (board item O7). All five publisher
feeds are now `"enabled": false` in the feed file, and one is polled only when
`AEGIS_JOB_INDIA_PUBLISHER_FEEDS` names it, for example `["businessline-markets"]`. An id
that is not a publisher feed stops the Indian poll and fails the run. When the owner confirms
a publisher's terms, turn its feed on in the file and add it to `CLEARED` in
`tests/unit/test_india_feeds.py`; taking it off the hold list (`docs/feed.md`) is a separate
step. The exchange feeds are as they were.

## Identity and dedup

- **Filings:** `XNSE:` or `XBOM:` plus the item's guid if it has one, otherwise BSE's
  attachment link plus the scrip code (one fund house PDF can serve hundreds of scrips),
  otherwise a SHA-256 of feed, link, title, description and time. A filing's only dedup
  alias is that identity: its link can be a shared listing page and its headline repeats
  ("X Limited: General Updates"), so neither may merge two filings.
- **Headlines:** the existing aliases (item id, canonical URL, exact normalised headline),
  so the same story from two publishers merges as it does for other providers.
- Everything then goes through the normal ingestion workflow: content hash,
  `first_seen_at`, `available_at`, signed provenance.

## Times

NSE and BSE write times as `11-Dec-2026 14:56:47` (also `02-May-2026 16:46`) in India
Standard Time with no zone; they are converted to UTC. Publisher feeds use RFC 822 or ISO
8601; a time without a zone is read as IST. `published_at` stays the source's claim;
consumers filter on `available_at`. It can be months old: the insider-trading feed read on
11 Dec 2026 listed filings of 2 May. Read contract v2 gives the lag, a `stale_on_arrival`
flag and the first NSE open after Aegis had the item ([feed.md](feed.md), "Market timing").

## Headlines built for filings

Filing items are titled with the company name only, so the headline is
`<company>: <what>`:

| Feed | What |
| --- | --- |
| Announcements | The text after "has informed the Exchange about", else the lead |
| Board meetings | The purpose, plus the meeting date |
| Financial results | "Financial results", the period, period end and audit status |
| Corporate actions | The exchange's PURPOSE text, plus the ex-date |
| Insider trading | "Insider trading disclosure" and the type of security |
| BSE | The item's description |

The NSE symbol comes from the attachment's file name (`TITAN_10122026235956_...`) when
there is one, so it is best-effort and unverified (one live example read `NAUKRI2`);
5 of 50 announcements in the live run had one. N2a links filings by scrip code and company name and uses the symbol only as a hint
(`docs/entity-linking.md`). The exchange category becomes an event type
(`docs/event-taxonomy.md`).

## Running it

    python -m aegis.jobs.daily --india-only          # one poll, providers skipped
    AEGIS_JOB_INDIA_ENABLED=true python -m aegis.jobs.daily   # with the providers

Both read the exchange feeds only, unless `AEGIS_JOB_INDIA_PUBLISHER_FEEDS` is set.

Settings are in [daily-job.md](daily-job.md). Tests use recorded fixtures in
`tests/fixtures/feeds/` (real NSE and BSE items trimmed to a few each, and a synthetic
publisher feed) and never touch the network: `tests/unit/test_india_feeds.py`, and the
end-to-end case in `tests/integration/test_daily_job.py`.

## Live run, 11 Dec 2026 (local database only)

This run predates full coverage: every feed, exchange or publisher, was cut at 50 items.

`python -m aegis.jobs.daily --india-only` at 09:50 UTC, `AEGIS_JOB_INDIA_LIMIT=50`, with
Moneycontrol still on: exit 0, 259 documents analysed and signed, none failed.

| Feed | HTTP | Items in feed | Kept | Distinct documents |
| --- | --- | --- | --- | --- |
| NSE Announcements | 200 | 904 | 50 | 50 |
| NSE Financial Results | 200 | 3 | 3 | 3 |
| NSE Board Meetings | 200 | 4 | 4 | 4 |
| NSE Corporate Actions | 200 | 2 | 2 | 2 |
| NSE Insider Trading | 200 | 20 | 20 | 12 |
| BSE Announcements | 200 | 7,215 | 50 | 50 |
| Economic Times Markets | 200 | 50 | 50 | 50 |
| Moneycontrol Market Reports | 200 | 4 | 4 | 4 |
| Business Standard Markets | 200 | 35 | 35 | 35 |
| BusinessLine Markets | 200 | 60 | 50 | 49 |

Requests: 16 (10 feeds and 6 robots.txt). The NSE NAV and BSE NAV exclusions removed
nothing in that run because the newest 50 items held no NAV notices.
