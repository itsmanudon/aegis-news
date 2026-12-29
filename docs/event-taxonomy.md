# India event taxonomy v2, near-duplicates and novelty

Board task N2b, 11 Dec 2026. Design: `stockviz-platform/docs/news-nlp-design-2026-12-11.md`,
sections 2 and 4. Two analyses run after entity linking (`docs/entity-linking.md`), in the
workflow stages `classify_india_events` and `score_novelty` (patch `india-events-novelty-v1`)
and in `python -m aegis.jobs.reanalyse`.

## Event types (`india_event`)

Code: `aegis/intelligence/india_events.py`. One row per event type found:

```json
{"result_type": "india_event", "label": "dividend", "confidence": 0.9,
 "rule": "exchange_category", "category": "INTERIM DIVIDEND - RS 1.25 PER SHARE"}
```

| Label | Meaning |
| --- | --- |
| `results` | Financial results |
| `guidance` | Guidance or outlook |
| `order_win` | Order win or contract (an order word and a winning word) |
| `acquisition_merger` | Acquisition, merger, amalgamation, demerger, scheme of arrangement |
| `fund_raise` | QIP, rights, preferential issue, allotment, NCDs, a raise with an amount |
| `dividend` | Dividend |
| `buyback` | Buyback |
| `bonus_split` | Bonus issue, split or sub-division |
| `rating_change` | Credit rating, upgrade or downgrade |
| `management_change` | Appointment, resignation, cessation |
| `pledge` | Promoter pledge, encumbrance, invocation |
| `insider_trade` | Insider trading or takeover-code disclosures |
| `bulk_block_deal` | Bulk or block deal |
| `regulatory_action` | SEBI or other regulatory action, penalty, orders passed |
| `litigation` | Court, tribunal, NCLT, SAT, arbitration |
| `plant_disruption` | Fire, accident, shutdown, strike |
| `sector_policy` | Government policy affecting a sector |
| `board_meeting` | Board meeting intimation or outcome (added to the design's list: the books' calendar needs it) |
| `routine` | Administrative filings: investor meets, trading window, certificates, interest payments, record dates |
| `other` | None of the above |

Where a label comes from, strongest first (`rule`):

1. `exchange_feed`, confidence 0.95: NSE's results, board-meeting and insider-trading feeds
   are one type each.
2. `exchange_category`, 0.9: the exchange's category for the filing (NSE's announcement
   subject, the corporate-action PURPOSE text), mapped by a table of substrings. Generic
   categories ("General Updates", BSE's "BSE Announcements") fall through to 3. How the
   first analysis finds it: "Finding a filing's metadata" in `docs/entity-linking.md`.
3. `keywords`, 0.6: rules over the headline and summary. Every rule that matches adds its
   label; `routine` is kept only when nothing else matched.

Revision 1 is rules only. The design's next step is a small classifier trained on
filing-labelled headlines, and the N4 gold set will measure both.

## Near-duplicates and novelty (`novelty`)

Code: `aegis/intelligence/novelty.py`. Each document is compared with the documents of the
24 hours before it. Only earlier documents count; "Which story was first" below says which
are earlier.

```json
{"result_type": "novelty", "entity_id": null, "cluster_id": "doc_…",
 "duplicate_of": "doc_…", "similarity": 0.88, "earlier": 1, "novelty": 50}
```

- **Cluster.** A headline that nearly repeats an earlier one (word-set Jaccard 0.6 or more,
  small words, numbers and legal forms left out) joins that story's cluster. Not when both
  are about companies and share none: exchange headlines are templates, and two companies'
  "INTERIM DIVIDEND - RS 1.25 PER SHARE" filings are two stories.
- **Document novelty** (the row without `entity_id`): 100 for the first story of its
  cluster in the window, halving with each earlier one (100, 50, 25, 13...).
- **Entity novelty** (one row per linked entity): an earlier document tells the same story
  about the entity when it is in the same cluster, or is about the entity too (relevance
  75+) and shares an event type other than `routine` or `other`. This joins a company's NSE
  and BSE copies of one announcement, whose headlines differ, and the news that follows.

It compares headlines, not embeddings: Aegis's baseline embeddings are hashed word
counts, no better than the word sets. A sentence-embedding model can replace the
similarity in a later revision.

### Which story was first (revision 2, 28 Dec 2026, issue #15)

Revision 1 ordered stories by `first_seen_at` alone. One poll reads a whole day of filings
within minutes, so inside it "first" meant whichever feed was read first. Now, of two stories:

1. **One that Aegis had already scored stays ahead** of one that was linked and typed only
   afterwards, whatever time the late one claims. A filing found a day late never takes
   "first" from what Aegis had, and analysing either again gives the same answer.
2. **Otherwise the earlier time wins.** For an NSE or BSE filing that is the exchange's time
   (`published_at`), when its feed's times are trusted (`trust_times` in
   `data/feeds/india.json`), and never later than `first_seen_at`. For everything else it is
   `first_seen_at`: a publisher's own time is a claim and is not used.
3. **On a tie** NSE goes before BSE, and both before news; then `first_seen_at`, then the id.

So NSE's and BSE's copies of one announcement score 100 for the one released first and 50 for
the other, whichever was read or scored first. The 24-hour window uses the same times, and
both stories must also have been first seen within 24 hours of each other.

Limits:

- **Rule 1 can apply inside one poll.** Documents are analysed side by side. When one copy is
  scored before the other has been linked and typed, it stays the first even if the exchange
  released it second. Two copies never both score as the first, unless they were linked and
  scored within the same few milliseconds.
- **Stored scores are not changed.** A `novelty` analysis with `model_version` `1` was ordered
  by `first_seen_at`. Analysing a document again adds a run with revision 2.
- The copies are joined by company and event type, so a copy whose company or type was not
  found is not joined.

## Local run, 11 Dec 2026

`python -m aegis.jobs.reanalyse` over N1's 259 documents in first-seen order (local
database, baseline models, no network): all 259 re-signed.

| | Documents | A typed event | `routine` | `other` |
| --- | --- | --- | --- | --- |
| Filings (NSE, BSE) | 121 | 35 | 71 | 15 |
| News headlines | 138 | 36 | 0 | 102 |

Most filings in a day are administrative (security-cover certificates, investor meets,
trading windows), so `routine` is the largest group. Most market headlines are wraps and
lists ("Top Nifty laggards of 2026") with no company event, so `other` leads news.

Novelty, document rows: 186 at 100, 46 between 1 and 50, 27 at 0 (repeated routine
notices: 16 trustee notices from LIC Housing Finance, 8 commercial-paper repayments from
Grasim). Examples: four exchange filings of Signatureglobal's credit rating score 100, 50, 25
and 12 for the company; the IndusInd Bank SAT story scores 100 in Business Standard and
50 in BusinessLine.

## Not in the feed yet

Both analyses are stored and signed, and `GET /api/v1/documents/{document_id}/intelligence`
returns them. The downstream feed carries them from read contract v2 (N3).
