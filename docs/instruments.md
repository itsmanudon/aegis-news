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
python -m aegis.entities.seed india.json --complete-on 2026-12-28   # a whole Indian list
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
- **`valid_from` and `valid_to`** on a listing are optional days from an exchange file
  ("Validity dates" below). Leave them out when the file does not say.
- **An open listing belongs to one entity.** The database allows one mapping without an end
  date per scheme, identifier and venue. A file that gives an open listing to a different
  entity skips it and names it under `listing_conflicts` in the report.
- **The seed never deletes.** A listing stored for an entity in the file that the file no
  longer lists stays open, and is named under `listings_not_in_file`, unless the file is a
  complete Indian list (`--complete-on`).

The whole file is validated before anything is written, the write is one transaction,
and running the same file again changes nothing. The command prints a report as JSON.
Exit code 2 means the file was rejected.

An entity that already exists under the same name is reused, so seeding can attach
listings to entities that were created earlier.

## Validity dates

Every mapping has two optional days, in the exchange's calendar (Indian time):

| Field | Meaning |
| --- | --- |
| `valid_from` | The first day the listing identified the company. **Null: unknown** |
| `valid_to` | The first day it no longer did. **Null: no end has been seen** |

**An unknown start stays null. Nothing fills it with a guess.** That is every ISIN and every
BSE code, and an NSE symbol with no recorded change. NSE's "date of listing" is not used:
in its file of 28 Dec 2026, 17 of the 418 symbol changes that led to a listed symbol are
dated before that symbol's listing date. `created_at` still says when Aegis stored the
mapping, which is not when it became true.

### Closing and returning

A rebuilt company list is applied with `--complete-on` and the day of the exchange files:

- **Dropped:** an open NSE, BSE or Indian ISIN listing that the list no longer gives its
  company is closed, with `valid_to` set to the list's day. The list shows only that the
  listing had gone by then, so the real end is on or before `valid_to`. When NSE's
  symbol-change file gives the exact day, that day is used, also later in place of a
  list's day. The company, its names and the mapping stay.
- **Returned:** a closed listing that a later list holds again gets a second mapping starting
  on that list's day, for the same company. The gap stays visible.
- **Without `--complete-on` nothing is closed** for being absent, and a closed listing is not
  reopened (`listings_closed_here` in the report). So reseeding `stockviz.json` cannot bring
  back an old symbol.
- **Refused, writing nothing:** a list older than dates already stored, and a list that would
  close more than 100 listings (`--close-limit`), which usually means one of the three
  files was missing. Run `--dry-run` first and read `mappings_closed`.

### Which mapping a document uses

The one valid on **the document's own day**: `published_at`, never later than
`first_seen_at`, or `first_seen_at` when the source gives no time (`aegis/entities/validity.py`).
This holds for a filing's scrip code and symbol, the `isin` of an `entity_link` row, and the
feed's `instruments` and listing filters. A company with no ISIN valid that day, such as
one already delisted, keeps its link with a null `isin`.

A null start cannot rule a mapping out. When two could hold on one day, a known start wins,
then the one that ended soonest. So a 2009 filing under a symbol given up in 2010 goes to
the company that gave it up, not to today's holder, and an ISIN that was replaced wins over
its replacement until the day it was dropped. The feed's `instruments` lists every mapping
that may have held.

### NSE's symbol and name changes

`aegis/entities/nse_changes.py` reads two public NSE files, dates written `07-MAR-2022`:

| File | Columns |
| --- | --- |
| `symbolchange.csv` | `NAME OF THE COMPANY`, `OLD SYMBOL`, `NEW SYMBOL`, `EFFECTIVE DATE` |
| `namechange.csv` | `SYMBOL`, `OLD NAME OF THE COMPANY`, `NEW NAME OF THE COMPANY`, `EFFECTIVE DATE` |

A company's symbols are followed back from the one it has now: each former symbol becomes a
closed mapping, and each change dates the symbol it led to. Former names become aliases,
without dates, because an old name still means the same company in a later story.

What is left out, and named or counted under `history` in the generator's report:

- **Changes whose company names disagree** with the listed company (a 1996 row under `SIEL`
  names a different one).
- **A former name that another company bears or bore** (`former_names_shared`), such as "Tata
  Motors Limited" for `TMPV`. As an alias it would leave both unresolved.
- **Changes after the day of the list** (`--list-date`).
- **Companies no longer listed.** Neither file has an ISIN, so nothing ties them to an entity.
  **Companies delisted before Aegis's first list (11 Dec 2026) are still missing**, and
  history before that day covers survivors only.

From NSE's files of 28 Dec 2026 (main board only; a local check, not committed): 1,084 symbol
changes, of which 510 were attached to 418 listed companies, and 1,074 aliases from former
names. 17 former names were shared and 2 name changes were refused.

### Migration

`mapping_validity_0001` adds the two nullable columns and lets a listing have several closed
periods, still with one open one. Rows stored before it keep null dates. Going back needs one
undated row per listing, so `downgrade` copies the dated rows to `asset_mappings_dated` and
keeps the open one, or the last to end; a later `upgrade` restores them all. While
downgraded, a closed listing looks current again.

`tests/fixtures/instruments/` holds made-up companies in the two formats. NSE's own files are
not committed.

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

- NSE's equity lists (symbol, name, ISIN): the main board's `EQUITY_L.csv` from
  `nsearchives.nseindia.com/content/equities/EQUITY_L.csv` and the SME (Emerge) board's
  `SME_EQUITY_L.csv` from `nsearchives.nseindia.com/emerge/corporates/content/SME_EQUITY_L.csv`.
- BSE's equity scrip master `BSE_EQ_SCRIP_<DDMMYYYY>.csv` (scrip code, ISIN, name, type,
  status), inside the `scrip.zip` BSE publishes for members at
  `www.bseindia.com/downloads/Help/file/scrip.zip`. It lists every scrip, traded that day
  or not, including suspended ones (they still file). Kept: type `EQ`, ISIN `INE…`; left
  out: the `1xxxxx` codes with a `#` ticker (a main-board scrip repeated under a second
  settlement), debt (`DB`, `GS`), funds (`MF`) and partly paid lines (`IN9…`). BSE's list
  of scrips API (`api.bseindia.com/…/ListofScripData`) refuses plain requests (403), so it
  is not used. A UDiFF equity bhavcopy is still accepted in `--bse`, but it lists only the
  scrips that traded that day.
- Only company equity shares are kept (ISIN `INE…` with security code `01` in characters
  8-9) unless NSE lists the ISIN; debentures and funds are left out. BSE cuts names at
  30 characters: where the cut falls inside the closing "Limited"/"Ltd" ("… Limite",
  "… L") the word is put back; other cut words ("… Finance & Commo") stay as BSE wrote them.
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
  --nse ~/aegis-data/instruments/nse_SME_EQUITY_L_20261211.csv \
  --bse ~/aegis-data/instruments/bse_EQ_SCRIP_20261211.csv \
  --symbol-changes ~/aegis-data/instruments/nse_symbolchange_20261211.csv \
  --name-changes ~/aegis-data/instruments/nse_namechange_20261211.csv \
  --list-date 2026-12-11 \
  --output ~/aegis-data/instruments/india.json \
  --sample data/instruments/india.sample.json
python -m aegis.entities.seed ~/aegis-data/instruments/india.json --complete-on 2026-12-11 --dry-run
```

The two change files and `--list-date` go together and are optional.

The full file (about 1.3 MB) lives outside git in `~/aegis-data/instruments/`, beside the
exchange files it was built from; `data/instruments/india.json` is ignored. The committed
`india.sample.json` holds the hand-aliased companies and 20 others for review.

**N1b, 11 Dec 2026: from the full equity masters** (NSE main board and SME lists and BSE's
scrip master, all of 11 Dec): 6,014 entities (3,232 on NSE, 6,003 on BSE, 3,221 on both),
15,249 mappings, 7,678 aliases, no ISIN listed twice by one exchange, 579 BSE rows that are
not equity shares and 96 BSE names cut short left out; 639 BSE names had their cut
"Limited"/"Ltd" put back.

The seed now finds an existing entity by its ISIN before its name: a renamed company keeps
its entity (BSE's master calls scrip 531628 "WEAGRO LIMITED", its bhavcopy of 10 Dec
"TEJASSVI AAHARAM LIMITED"; matching by name alone started a second, empty entity whose
listings all conflicted). Under a different name the seed's name is added as an alias.
Dry run against the N1 database: 1,515 entities created, 4,499 existing, 3,793 mappings
created, **no listing conflicts**, shared keys `alchemist` (two companies) and `pfizer`.
One ISIN changed since N1 (JOJO, a new face value): the new one is added, the old stays.
The local database was seeded; production seeding is the owner's call.

Local reanalysis of the 259 N1 documents, filings linked to their company before → after:
BSE 22 → 28 of 50, NSE 61 → 69 of 71. Every filing still unlinked is from an issuer with
no listed shares (Arka Fincap, DMI Finance, IFL Finance, Navi Finserv: debt only) or a
commercial paper (`GIL-…-CP`). Headlines at relevance 75+: Business Standard 13 → 14,
BusinessLine 14 → 15 (SpiceJet, listed on BSE only and suspended), Economic Times 10.

N1, 11 Dec 2026, from NSE's list of that day and BSE's bhavcopy of 10 Dec (superseded): 4,501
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
are reachable. The seed command always writes keys. NSE and BSE filings never use the
similarity score, whatever the size ([entity-linking.md](entity-linking.md)).

## Reading mappings

`GET /api/v1/assets/mappings` lists mappings ordered by `mapping_id`. Scope:
`feed:read`.

| Parameter | Meaning |
| --- | --- |
| `limit`, `cursor` | Paging, as on other collections |
| `as_of` | Only mappings created at or before this time |
| `valid_on` | Only mappings that may have held on this day; an unknown start passes |
| `entity_id` | Mappings of one entity |
| `scheme` | `exchange_symbol`, `isin` or `provider_id` |
| `venue`, `identifier` | Exact match |

Each mapping carries `valid_from` and `valid_to`. **Closed mappings are listed too**, so a
symbol can appear more than once, once per period: join on the dates, or ask with
`valid_on`. `as_of` goes by when the mapping was stored; the dates are what Aegis knows now,
so an end date can be one that was not known at `as_of`.

The incremental feed returns a document's instruments inside each bundle and can filter
by them. See [feed.md](feed.md).

## Limits to know

- **Most start dates are unknown**, and an end date seen from a list can be late by the time
  between two lists ("Validity dates" above).
- **A mapping added later links older documents too.** The link is computed when the
  feed is read. A consumer that must not look ahead should compare its own first-seen
  time for the link, not assume the link existed when the document was published.
  `GET /api/v1/assets/mappings?as_of=T` gives the mappings that existed at T.
- **Resolution is recorded per analysis.** Documents analysed before an entity was
  seeded are not linked to it until they are analysed again. The new link then carries the
  new analysis's `available_at`, and the runs before it stay readable
  ([feed.md](feed.md), "Run history").
