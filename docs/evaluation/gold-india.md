# The Indian test set (N4)

About 300 Indian items with hand labels: exchange filings and publisher headlines. They
measure the India pipeline (company linking, event type, and later per-company tone)
against labels a person has checked. Nothing is scored against the set until the owner
has reviewed it.

## Files

| File | Where | In git |
| --- | --- | --- |
| `scripts/gold_india.py` | the tool: `draft`, `check`, `template` | yes |
| `data/evaluation/gold_india_template.csv` | the empty sheet (header only) | yes |
| `~/aegis-data/gold-india/draft.csv` | the pipeline's own answers, untouched | no |
| `~/aegis-data/gold-india/labels.csv` | the pre-labelled sheet to review | no |

The filled sheets hold Economic Times, Business Standard and BusinessLine headlines. Those
stay local until the owner confirms the publishers' terms (see `docs/india-sources.md`),
so the sheets live outside the repository.

## The sheet

One row per item and company. An item with no listed company has one row with `company`
blank. `event_type` and `kind` are the same on every row of an item.

| Column | Meaning |
| --- | --- |
| `item_id` | `IN-001`… Filings first, then headlines |
| `document_id`, `source`, `kind`, `feed`, `seen_at`, `published_at`, `title`, `excerpt` | the document, as stored |
| `event_type` | one label from `docs/event-taxonomy.md` (taxonomy v2) |
| `company`, `isin` | a listed Indian company and its ISIN; a foreign or unlisted company keeps a name with a blank ISIN |
| `relevance_band` | `primary`, `secondary` or `mention` (below) |
| `tone` | for that company: `positive`, `negative` or `neutral` |
| `confidence` | `high` or `low`: how sure the labeller is about the item |
| `note` | why, where it is not obvious |
| `review` | for the owner: `ok`, `fixed` or `drop` |

Bands:

- **primary**: the story is about this company. For a filing, the filer. For a headline,
  its subject.
- **secondary**: named in the headline but not its subject (one of several names in a
  list or a market wrap).
- **mention**: in the body only, or in passing.

The bands map onto the linker's relevance scores: 90–100, 75–89, below 75.

## How the items were chosen

`draft` reads the signed documents in the local database. It takes every distinct
headline, deduplicated on the normalised title. It then fills the set with filings, taking
turns between the exchanges, then between each exchange's feeds and poll hours, with at
most two filings per filing company. Without that cap one issuer's identical debt notices
(Sammaan Capital filed 94) would fill the set. The same database and seed always give the
same set.

The local data came from two explicit local polls on 11 December 2026. The second,
run for N4 (limit 100 per source), added 239 documents: NSE 116, BSE 100, RSS feeds 24
(122 duplicates). The local database then held 498 documents.

| | Items |
| --- | --- |
| NSE filings | 104 (announcements 69, board meetings 16, insider trading 12, corporate actions 5, financial results 2) |
| BSE filings | 35 |
| BusinessLine headlines | 61 |
| Economic Times headlines | 59 |
| Business Standard headlines | 37 |
| Moneycontrol headlines | 4 |

Limits on the spread. Report these with any score from this set:

- **One day.** Every item was first seen on 11 December 2026. Publication dates are
  mostly December 2026 (279). The others are April 2026 (9), April 2024 (4), May 2026 (3)
  and November 2026 (2), with 3 blank. A quarterly results season is not in the set:
  there are only 4 `results` items.
- **BSE is thin.** The local BSE data names only 28 distinct companies, so BSE has 35
  items against NSE's 104.
- **No Moneycontrol depth.** Moneycontrol has no live feed (`docs/india-sources.md`), so
  it has only 4 old items.

A later poll over several weeks, across a results season, would fix the first two.

## The pre-labels

`labels.csv` holds Claude's best labels, written item by item from the title, the
excerpt and the company list (`india.json`). They start from the pipeline's answers in
`draft.csv`. Against those answers:

- **Event type:** 86 items changed (40 filings, 46 headlines).
- **Companies:** 28 wrong links removed, 50 missed companies added, 23 bands changed.
- **Tone:** set on every company row; the pipeline had none.

Where the pipeline went wrong:

- "BSE Limited" was matched on the exchange or the Sensex, not on the company.
- A company was matched inside another company's name: State Bank of India inside SBI
  Life, SBI Mutual Fund or SBI Securities; ITC inside ITC Hotels; LIC inside LIC Housing
  Finance; Indian Bank inside The South Indian Bank; HEG inside HEG Advanced Materials.
- Former names were not linked: Indiabulls Housing Finance is Sammaan Capital, not
  Indiabulls Limited.
- Short forms were missed: "AU Small Finance Bk", "Crompton", "Groww" (Billionbrains
  Garage Ventures).
- Event types were wrong in these ways:
  - Market wraps were labelled `results` or `guidance`.
  - SEBI's ESG rating-provider rules were labelled `rating_change`; they are
    `sector_policy`.
  - Trading-window closures were labelled `results` or `insider_trade`; they are
    `routine`.
  - Commercial paper repayments were labelled `other`; they are `routine`.

Policies the labels follow; change them in review if you disagree:

1. A board meeting intimation is `board_meeting`, whatever the stated purpose (dividend,
   fund raising). The purpose goes in the note.
2. Debt-only issuers (DMI Finance, ARKA FINCAP, IFL Finance, Navi Finserv, SMFG India
   Home Finance) and the InvIT have no company row: they have no listed shares.
3. An IPO of a company that is not yet listed is `fund_raise` with no company row.
   Investors named in passing (LIC as an anchor) are `mention`.
4. A filing's tone is `neutral` unless the title says which way it goes: an order won is
   positive, a recall or a tax demand negative.
5. Where the feed does not say what happened (a rating action, "orders passed", a general
   Reg 30 update), the tone is a guess, and `confidence` is `low`.

56 items are marked `low`. Review those first.

Final counts: 366 rows, 274 company rows (257 with an ISIN), 92 items with no company
(81 headlines). Tones: neutral 148, positive 82, negative 44.

## Reviewing

1. Open `labels.csv` in a spreadsheet. Sort by `confidence` so the `low` items come first.
2. For each row, set `review`:
   - `ok`: the row is right.
   - `fixed`: you corrected a field.
   - `drop`: the item should leave the set.
   To add a missed company, copy a row of the item and change the company fields.
3. Check the structure as you go:

   ```bash
   UV_NO_SYNC=1 PYTHONPATH=$PWD uv run python scripts/gold_india.py check \
       ~/aegis-data/gold-india/labels.csv --companies ~/aegis-data/instruments/india.json
   ```

4. When done, add `--reviewed`: it fails on any row without a review mark.

`check` validates the structure:

- columns and allowed values;
- ISIN format, and that the ISIN is in the company list;
- one document per item ID;
- no company listed twice for one item.

It never decides whether a label is right. Scoring is a separate step, after the review.
