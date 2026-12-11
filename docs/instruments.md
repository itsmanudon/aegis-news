# Instruments: entities, names and listings

Aegis links a news document to a tradable instrument in three steps. A model finds
mentions in the text. Resolution decides which curated entity a mention means. Asset
mappings say which listings identify that entity. This page covers the last two.

## Seeding

Entities and mappings are written by a command, not by a route. The list changes
rarely, and a write route would be one more surface to secure.

```sh
python -m aegis.entities.seed instruments.json --dry-run   # validate and report
python -m aegis.entities.seed instruments.json             # write
```

The file is a JSON array. Each item is one entity:

```json
[
  {
    "name": "Example Industries Limited",
    "aliases": ["Example Industries", "EIL"],
    "listings": [
      {"identifier": "EXAMPLE", "venue": "XNSE"},
      {"identifier": "500000", "venue": "XBOM"},
      {"scheme": "isin", "identifier": "INE000A01018"}
    ]
  }
]
```

- **`name`** is the canonical name. **`kind`** defaults to `organization`.
- **`aliases`** are other names the entity is known by in news text.
- **`listings`** are asset mappings. The default scheme is `exchange_symbol`, which
  needs a `venue`.
- **`venue` is an ISO 10383 market identifier code (MIC) from an allow-list**: `XNAS`,
  `XNYS`, `XASE`, `XNSE`, `XBOM`, `XLON`, `ARCX` and `BATS` (`aegis/entities/registry.py`,
  `MICS`). Exchange names, and four-letter codes that only look like a MIC such as
  `NYSE` or `NASD`, are rejected. Add a code to the list, checked against ISO 10383,
  when a new venue is needed.
- An entity listed on two venues is one item with two listings.
- **A listing belongs to one entity.** The database holds scheme, identifier and venue
  unique on their own. A file that gives an existing listing to a different entity
  skips it and names it under `listing_conflicts` in the report.
- **The seed only adds.** A listing stored for an entity in the file that the file no
  longer lists stays, and is named under `listings_not_in_file`. Remove it by hand if
  it is wrong.

The whole file is validated before anything is written, the write is one transaction,
and running the same file again changes nothing. The command prints a report as JSON.
Exit code 2 means the file was rejected.

An entity that already exists under the same name is reused, so seeding can attach
listings to entities that were created earlier.

## The StockViz seed file

`data/instruments/stockviz.json` lists StockViz's 161 symbols (32 built on 11 Nov 2026,
the other 129 added on 16 Nov 2026 from StockViz's `seed-data/companies.json`). Each
has its exchange listing (local ticker plus operating MIC) and a `provider_id` listing
`stockviz:<StockViz symbol>`, so StockViz can join on its own ticker strings. Names that
differ from the legal name carry aliases ("Google", "Amazon", "Disney", "P&G").

- US venues (Nasdaq or NYSE) were checked against FMP on 11 Nov 2026. Walmart is on
  Nasdaq.
- Other venues are operating MICs from the ISO 10383 list (publication of 9 Nov 2026):
  `XLON`, `XETR`, `XJPX` (Japan Exchange Group, for the Tokyo Stock Exchange; the
  segment MIC is `XTKS`), `XTSE` and `XNSE`.

Seed it, or reseed after StockViz changes its symbols, with
`python -m aegis.entities.seed data/instruments/stockviz.json`. Use `--dry-run` first.

The 129 added on 16 Nov 2026 are the Nifty 50 (exchange listing on `XNSE`) and US large
caps. The US ones carry only the `provider_id` listing for now: their venues were not
checked against a reference, so no exchange symbol is claimed. Common short names are
aliases ("Airtel", "SBI", "L&T", "Goldman Sachs", "3M").

## The Indian company list (N1)

`scripts/india_instruments.py` builds a seed file of every company listed on NSE or BSE,
from exchange files only (never Kite data):

- NSE's equity list `EQUITY_L.csv` (symbol, name, ISIN), from
  `nsearchives.nseindia.com/content/equities/EQUITY_L.csv`.
- A BSE equity bhavcopy in the UDiFF format (scrip code, ISIN, name), from
  `www.bseindia.com/download/BhavCopy/Equity/BhavCopy_BSE_CM_0_0_0_<YYYYMMDD>_F_0000.CSV`.
  It lists the scrips that traded that day, so a company with no BSE trade that day gets
  no BSE code. Only company equity shares are kept (ISIN `INE…` with security code `01`
  in characters 8-9); debentures and funds in the same file are left out.
- [`data/instruments/india_aliases.json`](../data/instruments/india_aliases.json): hand-kept
  aliases keyed by NSE symbol ("RIL", "SBI", "HDFC Bank", "L&T"). Leave out names that
  fit several companies ("HDFC", "Tata", "Adani", "Bajaj").
- [`data/instruments/stockviz.json`](../data/instruments/stockviz.json): where an entity
  there already lists the NSE symbol, its name is kept, so seeding adds the ISIN and BSE
  code to that entity instead of creating a second one with a clashing listing.

Each company is one entity, joined on ISIN, with its XNSE symbol, XBOM scrip code and
ISIN. Aliases are each exchange's name and the name without "Limited"/"Ltd". A BSE name
that is only a cut-off prefix of the NSE name (BSE truncates long names) is not used: it
would be a wrong alias for another company. The same inputs always give the same file.

```sh
python scripts/india_instruments.py \
  --nse ~/aegis-data/instruments/nse_EQUITY_L_20261211.csv \
  --bse ~/aegis-data/instruments/bse_bhavcopy_20261210.csv \
  --output ~/aegis-data/instruments/india.json \
  --sample data/instruments/india.sample.json
python -m aegis.entities.seed ~/aegis-data/instruments/india.json --dry-run
```

The full file (about 1.3 MB) lives outside git in `~/aegis-data/instruments/`, beside the
exchange files it was built from; `data/instruments/india.json` is ignored. The committed
`india.sample.json` holds the hand-aliased companies and 20 others for review.

Built on 11 Dec 2026 from NSE's list of that day and BSE's bhavcopy of 10 Dec: 4,501
entities (2,648 on NSE, 4,312 on BSE, 2,459 on both), 11,461 mappings, 5,700 aliases,
no ISIN listed twice by one exchange, 424 BSE rows that are not equity shares and 93 BSE
names cut short left out. Three company names cover two ISINs each (Future Enterprises,
GACM Technologies, Jain Irrigation: a second share line, DVR or a reissued ISIN); the seed
gives each one entity with both listings.

Dry run against a local database already holding `stockviz.json`: 4,444 entities
created, 57 existing (the 54 StockViz Indian companies, reused by name, and the 3 above),
11,407 mappings created, 54 existing, **no listing conflicts**, 61 listings not in the file
(the 54 StockViz `provider_id` listings and the 7 of the merged names: the seed only adds,
so they stay), and one shared key, `pfizer` (Pfizer Inc. and Pfizer Limited), which the
resolver leaves unresolved as it should. The local database was then seeded; production
seeding is the owner's call.

## How the offline profile finds mentions

The offline profile's extractor is `name-spans` (`runtime.name_spans`, 16 Nov 2026). It
takes every run of capitalised words, allowing "of", "and", "&", "the" inside a run and
joiners inside a word ("AT&T", "Coca-Cola", "Amazon.com"), and offers each run and every
part of it up to six words. The resolver keeps only the parts that equal a known name or
alias, so "Shares of Home Depot" links Home Depot and "Apple" links Apple Inc.

Revision 2 (same day): a part that lies wholly inside a finance phrase such as
"Price Target" or "Target Price" (`runtime.NON_NAME_PHRASES`) is not offered. In the
43 stored production headlines, revision 1 linked four analyst notes to Target
Corporation through "Price Target"; revision 2 links four headlines, each a real
mention (Amgen, Accenture, Simon Property Group, Bank of America).

The earlier `capitalized-spans` extractor matched only runs of two or more capitalised
words, so a headline naming "Apple" or "Nvidia" produced no mention. In production on
16 Nov 2026 that left 43 documents with no entity at all. `capitalized-spans` stays,
unchanged, for the public headline showcase, whose signed records pin it
(`config.headline_baseline`).

Documents analysed before the change keep their old analyses. New documents get the new
extractor.

## How a mention finds its entity

Each name and alias is stored under **match keys** in the `entity_names` table
(`resolution.match_keys`):

| Name | Keys |
| --- | --- |
| `Apple Inc.` | `apple inc`, `apple` |
| `The Coca-Cola Company` | `the coca cola company`, `coca cola` |
| `Reliance Industries Limited` | `reliance industries limited`, `reliance industries` |
| `Meridian Holdings` | `meridian holdings` |

A key is the name lower-cased with punctuation removed. A second key drops a leading
"the" and trailing legal forms such as Inc, Ltd, Limited, Corp, PLC and Pvt. Words such
as "Holdings" or "Group" are kept, because they tell real companies apart.

For each document, the candidates are the entities whose keys equal a key of one of the
document's mentions. That is an index lookup per mention. The cost follows the mentions
in the article, not the number of entities in the table.

The resolver then scores those candidates. A key match scores 1.0, with two exceptions
(resolver revision 3):

- **Kind.** When the extractor says a mention is a person or a location, it never matches
  an organisation, and so on. The offline extractor labels every span `other`, which
  decides nothing.
- **Short names.** A name of four characters or fewer matches only where it appears, as
  whole words and with the same capitalisation, in the entity's name or an alias. `SAP`
  matches `SAP SE`; `Sap` does not.

Names that differ from the legal name ("Amazon" for "Amazon.com, Inc.", "Google" for
"Alphabet Inc.") need an alias in the seed file. `tests/unit/test_entity_registry.py`
holds the disambiguation cases. Precision on real articles has not been measured.

### What stays unresolved, on purpose

- **A key shared by two entities.** If "Meridian" could be Meridian Ltd or Meridian Inc,
  the mention is left unresolved. The seed report lists such keys under `shared_keys`.
  Add a distinguishing alias, or accept that the short name is ambiguous.
- **Tickers.** Symbols identify listings; they are not used to match text. Many are
  ordinary words ("ALL", "IT", "ON"), and matching them would link unrelated articles.
- **Names the extraction model did not find.** Resolution only sees the mentions the
  model produced. Its recall is the ceiling for everything described here.

### Small curated sets

While the entities table holds 1,000 rows or fewer, every entity is also offered as a
candidate, which is how resolution worked before name keys existed. Entities written
without keys (test fixtures, the demo seed) therefore still resolve, and near-miss
spellings can still be scored by similarity. Beyond 1,000 entities only keyed entities
are reachable. The seed command always writes keys.

## Reading mappings

`GET /api/v1/assets/mappings` lists mappings ordered by `mapping_id`. Scope:
`feed:read`.

| Parameter | Meaning |
| --- | --- |
| `limit`, `cursor` | Paging, as on other collections |
| `as_of` | Only mappings created at or before this time |
| `entity_id` | Mappings of one entity |
| `scheme` | `exchange_symbol`, `isin` or `provider_id` |
| `venue`, `identifier` | Exact match |

The incremental feed returns a document's instruments inside each bundle and can filter
by them. See [feed.md](feed.md).

## Limits to know

- **Mappings are timeless.** A mapping has a creation time and no end date. A symbol
  that changes or is delisted needs a new seed file; the old mapping stays.
- **A mapping added later links older documents too.** The link is computed when the
  feed is read. A consumer that must not look ahead should compare its own first-seen
  time for the link, not assume the link existed when the document was published.
- **Resolution is recorded per analysis.** Documents analysed before an entity was
  seeded are not linked to it until they are analysed again.
