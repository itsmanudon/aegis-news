# Entity linking to ISIN and relevance

Board task N2a, 11 Dec 2026. Design: `stockviz-platform/docs/news-nlp-design-2026-12-11.md`,
sections 2 and 4.

Every analysed document gets an `entity_link` analysis: one row per entity the document is
about, with the entity's ISIN when it is a listed Indian company, a relevance from 0 to 100,
and how the entity was found. It runs after entity resolution, in the `link_entities`
workflow stage and in `python -m aegis.jobs.reanalyse`. Code: `aegis/intelligence/linking.py`
(the rules) and `aegis/intelligence/subjects.py` (the filing's company).

```json
{
  "result_type": "entity_link",
  "entity_id": "ent_…",
  "isin": "INE257A01026",
  "relevance": 100,
  "basis": "filing",
  "method": "scrip_code",
  "mentions": 0
}
```

| Field | Meaning |
| --- | --- |
| `isin` | From the entity's `isin` mapping (the company list) valid on the document's own day ([instruments.md](instruments.md), "Validity dates"). Null for companies with no Indian listing (Caterpillar, Goldman Sachs) or none that day |
| `relevance` | 0 is a passing mention, 100 the document's subject. Keep 75 and above for "this story is about the company" |
| `basis` | `filing` (the company that filed it), `headline`, or `body` (only in the text) |
| `method` | `scrip_code`, `company_name` or `symbol` for a filing; `headline_name` for the headline scan; `resolution` for the body |
| `mentions` | Body mentions the resolver linked to this entity |

A document about no known entity gets no `entity_link` analysis.

## Where entities come from

**The filing's company.** An NSE or BSE filing is about the company that filed it. N1's
collectors store the feed's company name, the BSE scrip code and a best-effort NSE symbol
as evidence on the collected item ("Finding a filing's metadata" below). The subject is
found by, in order:

1. the BSE scrip code: exact, when it is an equity code in the company list;
2. the company name: its match keys (and BSE's abbreviations expanded: Corpn, Inds, Engg,
   Mfg, Intl) must belong to exactly one entity;
3. the NSE symbol, a hint read from the attachment's file name: it settles a name that
   several entities share, or stands alone when the name finds nothing.

Otherwise the filing stays unlinked rather than guessed. Codes and symbols are read as they
stood on the filing's day.

### Filings need the company list, and exact names

Two rules for exchange filings, 29 Dec 2026. News keeps the loose matcher.

- **No near-miss spellings.** While Aegis stores 1,000 entities or fewer, the resolver also
  scores every one of them by similarity ([instruments.md](instruments.md), "Small curated
  sets"), which made Rain Industries into Reliance Industries at 100. In a filing a name
  matches only when it equals a stored name or alias, in the headline and in the text.
- **No links at all until the Indian company list is loaded.** That is when at least 1,000
  stored companies have an open NSE or BSE listing (`COMPANY_LIST` in
  `aegis/intelligence/subjects.py`; the full list has about 6,000). Before that a name can
  look unique only because its owner is not stored: with Pfizer Inc. alone, a filing by
  Pfizer Limited would be Pfizer Inc.'s.

Filings read without the list are stored, analysed and signed without a company, and the
daily job's report says so. [daily-job.md](daily-job.md), "Filings read before the company
list", gives the command that links them afterwards.

### Finding a filing's metadata

The item's row (`provider_articles`) gets its `document_id` only after the document's
workflow has ended, so the first analysis cannot use it. `filing_of` in
`aegis/intelligence/subjects.py` finds the row by either:

- its `document_id`, when it is set;
- otherwise the source and idempotency key the item was submitted with, which are also on
  the document's ingestion and are unique there. Both must be equal, and a row that already
  has another document is never used. Headline, link and company are not compared, so NSE's
  and BSE's copies, or two filings that share a listing page, each keep their own metadata.

Until 29 Dec 2026 (issue #39) only `document_id` was used, so **no first analysis found the
metadata**: filings were linked by headline and typed by keywords. On the 14 recorded
filings, through the daily job:

| First analysis | Before | After |
| --- | --- | --- |
| Metadata found | 0 | 14 |
| Linked by scrip code | 0 | 3 (every BSE filing) |
| Linked by company name | 0 | 10 |
| Linked by headline | 12 | 0 |
| Not linked | 2 | 1 (Tata Capital Housing Finance, not in the test's company list) |
| Typed by the exchange's feed or category | 0 | 11 |

**Analyses stored before the fix are not changed.** A filing whose only analysis is its
first one keeps its headline link and keyword types until it is analysed again with
`python -m aegis.jobs.reanalyse`, in first-seen order because novelty reads the earlier
documents. That adds a signed run with a new `available_at` and moves the document forward
in the feed.

**The headline.** Document text excludes the headline, so the linker scans it: every run of
capitalised words is looked up among stored names and resolved with the resolver's rules.
The longest span wins ("Bharat Heavy Electricals", not also "Bharat").

**The body.** The resolver's links for the extracted mentions.

## Relevance, revision 2

| Where | Relevance |
| --- | --- |
| The filing's own company | 100 |
| A filing's headline, anyone but the filer | 70 |
| A news headline, a short name that starts another company's | 70 |
| A news headline, the only linked entity there | 100 |
| A news headline, the first of several | 90 |
| A news headline, any other | 80 |
| Body only, first mention in the opening 300 characters | 60, plus 5 a further mention, at most 70 |
| Body only, later | 40, plus 5 a further mention, at most 70 |

Rules, not a trained model. N4's gold set will measure them.

**In a filing only the filer reaches 75, the score StockViz alerts from.** When the filer is
unknown, nobody does. A document is a filing when its collector stored filing metadata, or
when it came from an exchange's feed and the metadata was not found.

Revision 1 (until 29 Dec 2026) gave anyone in a filing's headline 80, and 90 or 100 when the
filer was unknown. "Reliance Commercial Finance Limited: Credit rating downgrade" then
scored Reliance Industries 100, because "Reliance" is its alias, and "... by CRISIL" scored
CRISIL. `tests/unit/test_filing_links.py` holds 17 such headlines: unlisted sister companies,
rating agencies, registrars, auditors, lenders, trustees and exchanges. Stored analyses keep
their old scores until the document is analysed again.

**News headlines: a short name another company shares scores 70** (29 Dec 2026). "Reliance" is
a short name of Reliance Industries, so "Reliance Power shares jump" scored it 100. A stored
short name now stays below 75 when the words right after it name another company: "Power",
"Capital", "Finance" and the like, "Home Finance" or "General Insurance", or "of Pakistan"
after "State Bank". The company's full name or an acronym such as "RIL" elsewhere in the
headline still counts in full. "Reliance shares rise 3%", "Reliance Jio ..." and "Tata Motors
cuts prices" score as before. The words are `COMPANY_WORDS` in `aegis/intelligence/linking.py`.

Still wrong in news, because no short word list tells them apart:

- A full name or acronym that starts an unlisted subsidiary's: "Tata Steel Downstream
  Products", "SBI Global Factors", "Kotak Mahindra Prime".
- A rating agency, lender or exchange named in a story about somebody else ("... downgraded by
  CRISIL") scores 80 to 100.
- A title-case headline such as "Reliance Capital Spending Rises" scores 70, so it does not
  alert.

## Resolver revision 4

Stored aliases are lowercase match keys, and a name of four characters or fewer matched only
where it was written with the same capitals, so an acronym alias ("TCS", "SBI", "HUL") could
never match. Revision 4 lets a name written wholly in capitals match an alias that differs
from the company's own name. "VISA" still does not match Visa Inc., and "sbi" does not match
State Bank of India.

## Local run, 11 Dec 2026

`python -m aegis.jobs.reanalyse` over the 259 documents of N1's live run (local database,
baseline models, no network): all 259 re-signed. Each document's `document_id` link was
already written, so its metadata was found; in a first analysis then it was not (see above).

| Source | Documents | With links | With a row of 75+ | Filing company found |
| --- | --- | --- | --- | --- |
| NSE | 71 | 61 | 61 | 61 |
| BSE | 50 | 22 | 22 | 22 |
| Economic Times | 50 | 18 | 10 | |
| BusinessLine | 49 | 17 | 14 | |
| Business Standard | 35 | 18 | 13 | |

Unlinked filings are mostly correct: BSE debt and commercial-paper codes for issuers with no
listed equity (ARKA FINCAP, DMI Finance), NSE SME and debt-only issuers, and a few equities
that did not trade on the day the company list was built from (RCC Cements, Polymac
Thermoformers). N1b closed that gap by building the list from the exchanges' full equity
masters: BSE 22 → 28 of 50 and NSE 61 → 69 of 71 filings linked, and every filing still
unlinked is from an issuer with no listed shares (`docs/instruments.md`).

Known noise: "BSE" written as the exchange in an article body links BSE Limited at 60, below
the 75 cutoff.

## Not in the feed yet

`entity_link` analyses are stored and signed, and the product API returns them with a
document's other analyses (`GET /api/v1/documents/{document_id}/intelligence`). The downstream feed (`/feed/documents`) does not carry them until read
contract v2 (N3), so StockViz's sync is unchanged.
