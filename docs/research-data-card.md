# Research data card: Aegis news and filings

For anyone using Aegis output in a study. State of `dev` on 29 Dec 2026. Lines marked
**[#36]**, **[#37]**, **[#38]** or **[#40]** describe a pull request open that day: they are
true only once it is merged. Everything else is in the code or the file named beside it.

**In short:** use contract v2, start day zero at the first NSE open after Aegis had the item,
never use v1 sentiment, and treat every label as unscored on Indian data.

## Sources and coverage

| Source | What Aegis gets | Limits |
| --- | --- | --- |
| NSE filings: announcements, results, board meetings, corporate actions, insider trading | Headline, short summary, company name, category, link. Never the filing itself | At most 50 items a feed a run (`docs/daily-job.md`). On 11 Dec 2026 the announcements feed held 904 (`docs/india-sources.md`). **[#36]** keeps every filing and reports each feed's coverage |
| BSE announcements | The same with a scrip code, and no category | Same limit: 50 kept of 7,215 items, over half of them fund NAV notices |
| Economic Times, Business Standard, BusinessLine | Feed headline and summary | Local only, held back (below) |
| NewsData.io, general and US companies | Headline and description | 10 articles a query, on the free plan's 12-hour delay (`docs/development/live-providers.md`) |

- **History starts when collection did.** The feeds list about the last day and there is no
  backfill. The Indian work was first run on 11 Dec 2026, locally.
- **The Indian feeds are off by default** (`AEGIS_JOB_INDIA_ENABLED`), and `.railway/railway.ts`
  does not turn them on. Check what the database you read holds before you count anything.
- The job is set to run once a day, at 21:30 UTC (03:00 in India).
- English only: a document marked as another language gets no analyses (`aegis/intelligence/common.py`).

## Day zero

| Time | Meaning | Use |
| --- | --- | --- |
| `published_at` | The source's own claim. It can be missing, or months old: a feed of 11 Dec 2026 listed a filing of 2 May | Never for day zero |
| `first_seen_at` | When Aegis recorded the item | The earliest a reader could know the headline |
| `available_at` | On a document: its first signed run. On an analysis: when that analysis was ready | The earliest a reader could know the link, type or tone |

**Day zero is the first NSE session that opens after the latest of `published_at`,
`first_seen_at` and the `available_at` of everything you use.** With one run a night, that is
usually the next morning's open, and prices may have moved already. Work the open out
yourself from an NSE calendar. **[#37]** adds `tradable_from`, `session`,
`observed_lag_seconds` and `stale_on_arrival` to v2 (calendar for 2026 and 2027): then use
`tradable_from`, check that `available_at` is not later, and leave out stale items.

NSE corporate actions have no `published_at`, because the feed's times are wrong
(`docs/india-sources.md`).

## What is point-in-time

| Yes | No |
| --- | --- |
| `first_seen_at`, and a document's `available_at` | **A feed bundle.** It is the latest signed run, so a reanalysis replaces it (`docs/feed.md`). **[#38]** adds `/api/v2/documents/{id}/runs`, every signed run with its time |
| Each analysis: never changed or deleted, with its own `available_at` and a signature (`docs/domain-model.md`) | **`instruments` and `canonical_name`.** Read from today's tables when you ask |
| `isin` in a link, as signed | **Company names.** Former names were added later and carry no dates (`docs/instruments.md`) |

- **The company list covers survivors only before 11 Dec 2026.** From then, a dropped listing is
  closed with a date and kept, provided each new list is applied with `--complete-on`.
  Companies delisted earlier are missing.
- **A null `valid_from` means unknown, not "always".** That is every ISIN and BSE code. An end
  date seen from a list can be late by the time between two lists. `docs/instruments.md`,
  "Validity dates".
- **Novelty says who Aegis saw first**, not who published first: one run reads a whole day of
  filings in minutes. **[#38]** orders filings by the exchange's time where it is trusted.
  Scores already stored keep the old order.

## Fields

| Field | Use it? |
| --- | --- |
| Title, source, `first_seen_at`, `available_at` | Yes |
| `links[]` with `isin` and `relevance` of 75 or more | With care: rules, not scored. Below 75 the company is only in the body, or is not the filer in a filing's headline. On `dev` a filing's first analysis misses its scrip code, name and category, so it links by headline. **[#40]** fixes new analyses; stored ones need a reanalysis |
| `india_event` | With care: rules, not scored. Check `rule`: `exchange_feed` and `exchange_category` come from the exchange, `keywords` is a guess from words. It gives no direction or size |
| `novelty` | With care: compares headlines in a 24-hour window (`docs/event-taxonomy.md`) |
| `links[].sentiment` (v2 entity tone) | Not as a tested signal: off by default, not scored on Aegis's own labels (`docs/tone-training.md`) |
| `sentiment` in v1 | **Never.** A word count, macro-F1 0.39 on 16 synthetic cases (`docs/feed.md`, "v1 sentiment") |
| `confidence` and `relevance` of links and event types | As ranks only: set by rules, not probabilities |

## Publishers held back

The Economic Times, Business Standard and BusinessLine are collected and analysed locally but
never enter the feed; Moneycontrol and Mint are off and on the same list
(`aegis/intelligence/hold.py`). The owner has not confirmed their terms. **So feed data has no
Indian publisher headlines from these five**, and a study on a local database that includes
them cannot be repeated from the feed.

## Still unmeasured

- **Accuracy of linking, event types and tone on Indian items.** The test set of about 300 items
  waits for the owner's review, comes from a single day and has 4 results filings
  (`docs/evaluation/gold-india.md`). Its unreviewed pre-labels disagree with the pipeline on 86
  event types, 28 wrong links and 50 missed companies.
- **Coverage per day** over weeks, or in a results season.
- **How often** a listing, symbol or name is missing or wrong on a given past day.
- **Whether any field predicts returns.** Nothing in this repository tests that.

The only scores are on Gold v3: 16 short synthetic English cases, one reviewer, none of them
Indian filings (`README.md`, "Evaluation and performance").
