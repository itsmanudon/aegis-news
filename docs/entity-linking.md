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
with the document. The subject is found by, in order:

1. the BSE scrip code: exact, when it is an equity code in the company list;
2. the company name: its match keys (and BSE's abbreviations expanded: Corpn, Inds, Engg,
   Mfg, Intl) must belong to exactly one entity;
3. the NSE symbol, a hint read from the attachment's file name: it settles a name that
   several entities share, or stands alone when the name finds nothing.

Otherwise the filing stays unlinked rather than guessed. Codes and symbols are read as they
stood on the filing's day.

**The headline.** Document text excludes the headline, so the linker scans it: every run of
capitalised words is looked up among stored names and resolved with the resolver's rules.
The longest span wins ("Bharat Heavy Electricals", not also "Bharat").

**The body.** The resolver's links for the extracted mentions.

## Relevance, revision 1

| Where | Relevance |
| --- | --- |
| The filing's own company | 100 |
| Headline, the only linked entity there | 100 |
| Headline, the first of several | 90 |
| Headline, any other; or anyone but the filer in a filing's headline | 80 |
| Body only, first mention in the opening 300 characters | 60, plus 5 a further mention, at most 70 |
| Body only, later | 40, plus 5 a further mention, at most 70 |

Rules, not a trained model. N4's gold set will measure them.

## Resolver revision 4

Stored aliases are lowercase match keys, and a name of four characters or fewer matched only
where it was written with the same capitals, so an acronym alias ("TCS", "SBI", "HUL") could
never match. Revision 4 lets a name written wholly in capitals match an alias that differs
from the company's own name. "VISA" still does not match Visa Inc., and "sbi" does not match
State Bank of India.

## Local run, 11 Dec 2026

`python -m aegis.jobs.reanalyse` over the 259 documents of N1's live run (local database,
baseline models, no network): all 259 re-signed.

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
