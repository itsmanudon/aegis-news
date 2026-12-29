# What grows in Postgres, and a retention rule to decide

**Status: a proposal, 29 Dec 2026. Nothing prunes these tables today, and no pruning is
built.** The owner decides. The shared Postgres also holds StockViz.

## What a night adds

Measured with synthetic filings through the real daily job: `offline` profile, a 6,000-company
list, local Postgres 16 and MinIO. Production was not measured. Real filings differ in length,
and how many are new each night is not known yet.

| Night | Filings stored | Analysed and signed | Postgres growth |
| --- | --- | --- | --- |
| 1 | 3,400 | 1,500 | 77 MB |
| 2 | 0 | 1,500 | 60 MB |
| 3 | 1,500 | 1,500 | 67 MB |

So about **40 KB for each filing analysed**, and 5 KB for each one stored. At the limit of
1,500 a night (`AEGIS_JOB_INDIA_ANALYSIS_LIMIT`) that is about 17 GB over 250 trading days.
News from the keyed providers is about 250 articles a night at most, and was not measured.

Night 3 by table:

| Table | MB | Share | What it is | Can a row be deleted? |
| --- | --- | --- | --- | --- |
| `outbox_events` | 15.7 | 23% | One message per ingestion, document and analysis, for a publisher | Yes. **Nothing sends or reads them**: no code sets `dispatched_at`, and they repeat what the other tables hold |
| `provenance_records` | 13.8 | 21% | The signed records, one row each | Not without failing verification |
| `analyses` | 12.1 | 18% | Every result of every run | No: a trigger refuses |
| `signed_manifests` | 9.3 | 14% | The signatures | No: a trigger refuses |
| `entity_mentions` | 7.9 | 12% | Names found in the text | Not without failing verification: they are hashed into the manifest |
| `provider_articles`, `provider_evidence`, aliases | 5.6 | 8% | The request and the exchange's metadata | No: they stop a filing being stored twice, and hold the scrip code re-analysis reads |
| Documents, ingestions, raw objects, journal, run reports | 2.8 | 4% | | Not worth it |

Of the result bytes in `analyses`, about three quarters are each document's extraction (27%),
resolution (27%) and embedding (21%). The feed never carries the extraction or the embedding.

## Proposed rule

1. **Delete `outbox_events` older than 30 days.** It is the largest table, holds no fact that
   is not stored elsewhere, and has no reader. Growth falls from 67 to about 51 MB a night,
   and the table levels off near 0.5 GB. If a publisher is ever added, the rule becomes
   "sent, and older than 30 days".
2. **Keep everything signed, for good**: documents, analyses, provenance records, manifests
   and mentions. Deleting any of them breaks `verify`, the run history (`docs/feed.md`, "Run
   history") and point-in-time research.
3. **Keep `provider_articles` and `provider_evidence`.** Without them an old filing that a feed
   still lists would be stored and delivered again.
4. **Look again at 5 GB**, about 100 nights at the limit with rule 1.

Deleting makes space reusable inside Postgres. The files on disk shrink only with
`VACUUM FULL`, which locks the table. Taking a backup first is the owner's step.

## Questions for the owner

- Is 30 days right for the outbox, or should Aegis stop writing it until something reads it?
  Not writing it saves the same space with nothing to run, but is a change to the ingestion
  and analysis code and its tests.
- If 13 GB a year of signed records is still too much, the next step is storing less, not
  deleting: for filings, leave out the embedding, and the extraction and resolution of a text
  that repeats the headline. That changes what is signed, so it needs its own decision.
- How large may the shared Postgres volume get? Its size and price on Railway were not
  checked.
