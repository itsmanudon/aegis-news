# Incremental document feed

`GET /api/v1/feed/documents` lets a downstream service copy signed documents on a
schedule, taking only what changed since its last call. It was added for StockViz's
nightly sync. The route is additive: no existing route or record changed.

## Position and availability

A document enters the feed when its first provenance manifest is signed. Two stamps on
the `documents` table record this, written by `AnalysisPipeline.sign` in the signing
transaction:

| Column | Meaning | Changes |
| --- | --- | --- |
| `available_at` | When the first signed run completed. This is when Aegis made the document available. | Never |
| `last_signed_at` | When the latest signed run completed. Equal to `available_at` until the document is analysed again. | On every later signed run |

The feed is ordered by `(signed_xid, document_id)` ascending, where `signed_xid` is the
id of the transaction that signed the document last. A row is returned only once every
transaction with a lower id has ended, so a signing transaction that commits late holds
the feed back until it commits, and is never skipped. Clocks play no part. A document that
is analysed and signed again moves forward and is returned once more, with its new
analyses, so a consumer that upserts by `document_id` stays current.

Cursors issued before 11 Nov 2026 were positioned by `last_signed_at` and are refused with
422. Start again with `since`.

**A bundle is the document as of its latest signed run.** It carries only the analyses
that run signed, and the instruments and events that follow from them. Analyses from an
earlier run, and analyses no run has signed yet, are left out. A consumer replaces what
it holds for the document; an instrument link or event missing from the new bundle is
gone. The `manifests` list still covers every run, oldest first, so the last entry is
the run the bundle describes. The earlier runs themselves stay readable: see "Run
history". One gap remains: the instrument filter (`scheme`, `venue`,
`identifier`) matches a resolution from any run, so a filtered page can return a
document whose latest run no longer links to that instrument.

A document that was never signed is not in the feed.

The stamps are not part of the canonical `NewsDocument` record. That record is hashed
into the signed manifest, so a field written after signing would make verification
fail. Routes that return `NewsDocument` are unchanged.

## Request

Scope: `feed:read`. It reaches the feed's own routes (v1, v2, run history, manifests and
keys) and `GET /api/v1/assets/mappings` only, so a consumer that syncs the feed holds no
scope for article text. `documents:read` and
`events:read` do not open the feed. See `docs/security-crypto.md` for minting a service
token.

| Parameter | Type | Default | Meaning |
| --- | --- | --- | --- |
| `limit` | integer, 1 to 100 | 50 | Page size |
| `cursor` | opaque string | none | Resume position: a `resume_cursor` or `next_cursor` from an earlier response |
| `since` | timestamp with offset | none | Only documents last signed at or after it, when there is no cursor. Inclusive. |
| `mapped` | boolean | false | Only documents linked to at least one instrument |
| `scheme`, `venue`, `identifier` | string | none | Only documents linked to a matching listing. Each implies `mapped`. `venue` is a MIC code. |

Give `cursor` or `since`, not both. With neither, the feed starts from the beginning.
A cursor belongs to the filters it was issued with; sending it with different filters
returns 422.
An invalid cursor, a timestamp without an offset, or both parameters together return
422 with `INVALID_ARGUMENT`.

## Response

```json
{
  "data": [
    {
      "document": {},
      "source": {},
      "analyses": [],
      "instruments": [],
      "events": [],
      "manifests": []
    }
  ],
  "as_of": "2026-11-10T14:03:40Z",
  "pagination": {"has_more": false, "next_cursor": null},
  "resume_cursor": "opaque",
  "meta": {"request_id": "opaque-id", "api_version": "v1"}
}
```

- **`resume_cursor`** is always present, also on an empty page. Store it and send it as
  `cursor` on the next sync. When `has_more` is true, `next_cursor` holds the same value.
- **`as_of`** is the request time. Analyses, events and mappings are read as of it.
- **`document`**: identifiers, `title`, `url` (the ingestion's source URL), `language`,
  the publisher's `published_at`, `first_seen_at`, `ingested_at`, `created_at`,
  `available_at`, `last_signed_at` and `revision`. There is no `text`.
- **`source`**: the canonical `Source` record.
- **`analyses`**: canonical `AnalysisResult` records of type `topic`, `sentiment` and
  `entity_resolution`, each with provider, model name, model version, configuration
  hash and its own `available_at`. Ordered by `available_at`, then `analysis_id`.
  The `sentiment` is a baseline, not for research: see "v1 sentiment" below.
- **`entities`**: every entity the document resolved to, mapped to a listing or not, with
  its name, kind, the resolving analysis and the best resolution confidence.
- **`instruments`**: one entry per asset mapping of an entity the document resolved to that
  may have held on the document's own day (`docs/instruments.md`, "Validity dates"),
  with the mapping's scheme, identifier and venue, the resolving analysis and the best
  resolution confidence. Entities with no mapping are not listed. A filtered feed still
  returns all of a document's instruments, not only the matching one. How entities and
  mappings are seeded and matched is in [instruments.md](instruments.md).
- **`events`**: identifier, revision, `event_type` and `confidence` from the extraction
  that produced the event, `occurred_at`, `available_at` and the analysis identifier.
- **`manifests`**: the hash, key identifier and signing time of each signed manifest
  that covers the document, oldest first.

### v1 sentiment is a baseline, not a research feature

**Do not use v1's `sentiment` as a research feature, a trading signal or a label.** In the
`offline` profile, which the daily job runs (`docs/daily-job.md`), it comes from
`lexicon-sentiment`: it counts positive and negative words from a fixed list. On the Gold v3
set it scored **macro-F1 0.39 (accuracy 0.50) on 16 short synthetic English cases**
(`docs/evaluation/evidence/gold-v3/comparison.md`), and it has not been measured on Indian
filings or headlines. It scores the whole document, not a company.

- **How to recognise it:** `analysis_type` is `sentiment`, `model_name` is
  `lexicon-sentiment` and `provider` is `local-baseline`.
- **What to use instead:** v2, which leaves it out. Its `links[].sentiment` is a different,
  trained model, off by default ("Contract v2").
- **Why v1 has no quality label:** v1 is unchanged for its consumers. A field inside an
  analysis would change bytes that are hashed into the signed manifest, so verification
  would fail for every document already signed. A field beside it would say only what
  `model_name` already does.

## Withdrawals

Aegis never ingests a known article again, and the free provider tiers send no
corrections or retractions. When a document must go (a publisher takedown, wrong
content), the owner withdraws it:

    python -m aegis.jobs.withdraw DOCUMENT_ID --reason "publisher takedown"

The document moves forward in the feed and is delivered once more as a tombstone:
`withdrawal` carries `withdrawn_at` and `reason`, and `analyses`, `entities`,
`instruments` and `events` are empty. A consumer deletes what it holds for that
document. Every other bundle has `withdrawal: null`. Aegis keeps the rows and the signed
manifests. Other read routes, such as `/api/v1/documents`, still return the document.

## Instruments added later

The cursor moves on signing time, and seeding a mapping does not touch documents. So a
mapping added after a document was delivered never brings that document back, and a
consumer using `mapped` or a listing filter never receives a document that had no mapping
when it was read.

For a sync, read the feed without instrument filters, keep each bundle's `entities`, and
read `GET /api/v1/assets/mappings` whole on every sync (the list is small). Join the two
locally, using a mapping's `valid_from` and `valid_to` when they are set: closed mappings
stay in the list. A new mapping then applies to every document already held. The `instruments`
field and the filters stay for one-off reads.

## Verifying a bundle offline

Two more routes under the same `feed:read` scope:

- `GET /api/v1/feed/keys` returns the Ed25519 public key manifests are signed with, as
  `key_id` and PEM. Pin it. A new key id means a rotation.
- `GET /api/v1/feed/manifests/{manifest_hash}` returns one manifest listed in a bundle's
  `manifests`: records of ids and SHA-256 hashes, the chain hashes, the key id and the
  signature. It holds no article text.

`aegis/provenance/consumer.py` is the reference check, written with only the standard
library and `cryptography` so a consumer can copy it. Given a bundle, its latest manifest
and the pinned key, it checks the signature, the hash chain, that the manifest names the
bundle's document, and that every analysis in the bundle hashes to its signed record.
`tests/integration/test_mvp.py` runs it against JSON read through the API.

What it cannot check: the document and the raw content are hashed with their text, which
the feed never sends. The title, URL, source, `available_at`, entities, instruments and
events rest on the authenticated transport.

## What the feed never returns

- Article text, in `document` or anywhere else.
- `entity_extraction` and `event_extraction` analyses, whose outputs quote the article.
- Event `summary`, which is an article excerpt.
- `embedding` analyses.

`tests/integration/test_feed.py` asserts this against a seeded database.

## Point-in-time use

A consumer that must not look ahead should order and filter by `available_at`, never by
`published_at`, and should treat each analysis as known from that analysis's own
`available_at`. For Indian documents, v2's `tradable_from` gives day zero; see "Market
timing".

## Migration

`feed_0001` adds the two columns, the `document_feed_position` index and an index on
`signed_manifests.created_at`. It stamps documents that were signed before the
migration from the manifests that already cover them.

## Publishers held back

Headlines from publishers whose terms the owner has not yet confirmed never enter the feed,
even when collected locally or found by a news provider: The Economic Times, Business
Standard, The Hindu BusinessLine, Moneycontrol and Mint. Their own feeds are off in
`data/feeds/india.json`.
A document is held when its source's home page or its link's host is on the list in
`aegis/intelligence/hold.py`. When the owner confirms a publisher's terms (board item O7),
remove it from that list. The public showcase cannot publish them either: it publishes only
the sources on its own allow-list (`aegis/showcase/sources.py`).

## Run history

`GET /api/v2/documents/{document_id}/runs` (28 Dec 2026, issue #13) returns every signed run
of one document, oldest first. Use it to rebuild what the feed said about a document at a
time in the past; a bundle alone cannot, because it is the latest run only.

**The runs were always kept.** Each run adds new `analyses` rows and one signed manifest that
names them, and database triggers refuse to change or delete either. So the route covers
runs signed before it existed. Nothing was backfilled.

| Parameter | Type | Default | Meaning |
| --- | --- | --- | --- |
| `limit` | integer, 1 to 100 | 50 | Page size |
| `cursor` | opaque string | none | `next_cursor` from the page before. It belongs to that document and keeps the first page's `as_of` |
| `as_of` | timestamp with offset | now | Only runs signed at or before it |

Each entry of `data` holds the run's `manifest` (`manifest_hash`, `key_id`, `signed_at`) and
the `analyses`, `links`, `india_event` and `novelty` of that run, exactly as a v2 bundle
carried them from `signed_at` until the next run was signed. **The last entry at
`as_of=T` is what was known at T.** `as_of` and `withdrawal` sit beside `data`.

The scope is `feed:read` and the feed's rules hold: no article text, extraction, embedding or
document-level sentiment. A document that was unknown, unsigned at `as_of` or from a
publisher held back returns 404. A withdrawn document returns its runs' manifests with
nothing in them, whatever `as_of` says.

Two things a run does not freeze:

- **`links[].canonical_name`** is the company's name now. `entity_id` and `isin` are as signed.
- **Listings.** A mapping has only a `created_at`. Read `GET /api/v1/assets/mappings?as_of=T`
  for the mappings that existed at T and join them on `entity_id`.

## Contract v2

`GET /api/v2/feed/documents` (scope `feed:read`) and
`GET /api/v2/documents/{id}/intelligence` (scope `documents:read`) were added on
12 Dec 2026 (board N3d). v1 is unchanged and stays served.

What v2 changes:

- **No document-level sentiment.** The light and full profiles' document model is
  non-commercial and switched off (`docs/sentiment-licences.md`). v2 leaves document-level
  `sentiment` analyses out of `analyses`, and the document route also leaves out their
  provenance records.
- **Entity tone (N3g, 12 Dec 2026, additive).** The N3 model scores each company found in
  the headline or a filing's own company. Its analysis has `analysis_type` `sentiment`,
  one result per company (`entity_id` set) and a `model_name` starting `aegis-tone/`;
  v2 carries it in `analyses` and as `links[].sentiment`. It is absent while the stage
  is off, which is the default (`docs/tone-training.md`). v1 never carries it.
- **`analyses`** carries `topic`, `entity_resolution`, `entity_link`, `india_event`,
  `novelty` and entity tone from the latest signed run, so every typed field below can
  be checked against the signed manifest.
- **`links`**: one entry per company the document is about, from `entity_link`, highest
  `relevance` first: `entity_id`, `canonical_name`, `isin` (when listed), `relevance`
  (0 to 100; keep 75 and above for "about this company"), `basis` (`filing`, `headline`
  or `body`), `method`, `mentions`, and that company's `novelty` and `earlier` from the
  `novelty` analysis when scored (else null). `analysis_id` names the source analysis and
  `available_at` (28 Dec 2026, additive) is when that analysis was available: drop a link
  whose `available_at` is after your cutoff. The link's `novelty` and `sentiment` come from
  later analyses of the same run, whose own times are in `analyses`.
  `sentiment` is that company's tone, or null: `label` (`negative`, `neutral`,
  `positive`), `score` (P(positive) minus P(negative), -1 to 1), `confidence`, `model`
  (the base it was trained from) and the tone `analysis_id`. See `docs/entity-linking.md`.
- **`india_event`**: the event type from India taxonomy v2 (`label`, `confidence`,
  `rule`, `category`, `analysis_id`), or null. See `docs/event-taxonomy.md`.
- **`novelty`**: the document's near-duplicate cluster (`cluster_id`, `duplicate_of`,
  `similarity`, `earlier`, `novelty`, `analysis_id`), or null.
- **`session`, `tradable_from`, `observed_lag_seconds`, `stale_on_arrival`** (28 Dec 2026,
  additive): when an NSE- or BSE-linked document could first be acted on. See "Market
  timing" below.
- `meta.api_version` is `"v2"`.

What stays as v1: the parameters (`limit`, `cursor`, `since`, `mapped`, `scheme`,
`venue`, `identifier`), ordering, paging, `resume_cursor`, withdrawals, instruments,
events and manifests, and the publisher hold below. **Cursors are shared**: a v1
`resume_cursor` resumes a v2 sync and back, so a consumer switches without a resync.
The routes are in `schemas/openapi/v1.json` beside v1's (one OpenAPI document for the
service). `tests/integration/test_feed_v2.py` asserts all of this. Recorded responses for
StockViz are in `stockviz-platform/docs/contracts/recorded/v2-*.json`.

## Market timing

Four optional fields on each v2 feed item and on the v2 document route (issues #10 and
#11). They are null unless the document is linked to NSE or BSE: a filing from either
exchange, or a document with a resolved or linked company listed on `XNSE` or `XBOM`. They
are null on a withdrawal. v1 does not carry them.

| Field | Meaning |
| --- | --- |
| `session` | Where the base time falls at NSE: `pre_open` (before 09:15 IST on a trading day), `regular` (09:15 up to 15:30), `post_close` (15:30 or later) or `non_trading_day` |
| `tradable_from` | The first full-session NSE open, 09:15 IST, strictly after the base time, in UTC. An item known exactly at 09:15:00 gets the next day's open |
| `observed_lag_seconds` | `first_seen_at` minus `published_at`. Negative when the source's time is after Aegis saw the item. Null without a `published_at` |
| `stale_on_arrival` | The lag is above 48 hours. Null without a `published_at` |

**The base time is the later of `published_at` and `first_seen_at`.** `published_at` stays
the source's claim, unchanged, and it can be months old: NSE's insider-trading feed of
11 Dec 2026 still listed filings of 2 May. `first_seen_at` is when Aegis recorded the item.
An item is never placed before Aegis had it, nor before the source says it was out. Without
a trusted `published_at` (NSE corporate actions) the base is `first_seen_at`.

So `session` says when Aegis knew, not when the exchange released the filing. The daily job
polls at 03:00 IST, so most items are `pre_open` or `non_trading_day` whatever hour the
company filed at. `first_seen_at` is stamped when an item is submitted for analysis; if a
stored item waits for a later run, the wait is part of the lag.

### Day zero for research

- **Use the session that opens at `tradable_from`.** Never use `published_at`: it can put
  day zero months before anyone reading Aegis could act.
- **When it trades on what Aegis computed** (links, event type, tone), use the first open
  after the latest of `published_at`, `first_seen_at` and `available_at`. That is
  `tradable_from` unless signing finished after that open.
- **Leave out `stale_on_arrival` items** from event studies, or study them apart: the market
  may have had the news long before.
- **A null `tradable_from` is unknown.** Drop the item; do not fall back to `published_at`.
- The market may already have moved between the filing and `tradable_from`. The fields say
  when a reader of Aegis could act, not when prices reacted.

### Calendar

`aegis/intelligence/market_time.py` holds the holidays, taken from StockViz's
`india_holidays.py`. **Only 2026 and 2027 are listed** (2027 from NSE circular CMTR78111). A base time in another year gets null
`session` and `tradable_from`, and so does `tradable_from` after the last open of 2027,
because the next open is in a year whose list is not known. The lag fields need no calendar.
BSE items use the same hours and holidays: the exchanges publish one list.

Special sessions:

- A weekend day with a full 09:15 to 15:30 session is a trading day (Budget Sunday,
  1 Feb 2026).
- Diwali Muhurat (one hour; Sunday 8 Nov in 2026) and short Saturday sessions, such as
  disaster-recovery drills, are not. Those days are `non_trading_day` and `tradable_from`
  passes over them.

**Each year, add the exchanges' list** to `HOLIDAYS` when it is published (usually November
or December), and any holiday announced during the year. The fields are computed when the
feed is read, so an added list applies to every document at once, but the cursor does not
bring back documents a consumer already holds. After a calendar change a consumer re-reads
from `since`, or computes the open itself.

The fields are not in the signed manifest. A consumer can recompute them from
`published_at` and `first_seen_at`, which rest on the authenticated transport.
