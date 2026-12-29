"""Build the Indian company seed file for `python -m aegis.entities.seed`, from exchange files.

    python scripts/india_instruments.py \\
        --nse ~/aegis-data/instruments/nse_EQUITY_L_20261211.csv \\
        --nse ~/aegis-data/instruments/nse_SME_EQUITY_L_20261211.csv \\
        --bse ~/aegis-data/instruments/bse_EQ_SCRIP_20261211.csv \\
        --symbol-changes ~/aegis-data/instruments/nse_symbolchange_20261211.csv \\
        --name-changes ~/aegis-data/instruments/nse_namechange_20261211.csv \\
        --list-date 2026-12-11 \\
        --output ~/aegis-data/instruments/india.json \\
        --sample data/instruments/india.sample.json

Inputs, all public exchange files (never Kite data):

- NSE's equity lists: EQUITY_L.csv (main board) and SME_EQUITY_L.csv (Emerge), symbol,
  company name, ISIN. `--nse` may be given more than once.
- BSE's equity scrip master, BSE_EQ_SCRIP_<DDMMYYYY>.csv from the scrip.zip BSE publishes
  for members: every listed scrip, traded that day or not, with scrip code, ISIN and name.
  A UDiFF equity bhavcopy is still accepted, but it lists only the scrips that traded that
  day. `--bse` may be given more than once.
- `data/instruments/india_aliases.json`: hand-kept aliases keyed by NSE symbol.
- `data/instruments/stockviz.json`: where an entity there already lists the NSE symbol,
  its name is kept, so seeding adds the ISIN and BSE code to that entity instead of
  creating a second one.

- Optional: NSE's symbol-change and name-change files (aegis/entities/nse_changes.py). They
  add former symbols with their dates, and former names as aliases. ``--list-date`` is the
  day of the equity lists; a change after it is left out.

One entity per company, joined on ISIN, with its NSE symbol (XNSE), BSE scrip code (XBOM)
and ISIN. Aliases: each exchange's company name and the name without "Limited"/"Ltd".
The same inputs always give the same file.
"""

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any

from aegis.entities.nse_changes import histories, name_changes, symbol_changes
from aegis.entities.registry import ISIN, InstrumentSeed
from aegis.intelligence.resolution import match_keys, normalized_name

ROOT = Path(__file__).resolve().parents[1]
LEGAL = re.compile(r"[\s,.]*\b(limited|ltd)\b\.?\s*$", re.I)
# BSE's files cut scrip names at 30 characters. A cut that falls inside the closing
# "Limited" or "Ltd" leaves "... Limite", "... L" or "... Lt", which no headline spells.
BSE_NAME_CAP = 30
CUT_LEGAL = re.compile(r"\s(L|Li|Lim|Limi|Limit|Limite|Lt)\.?$", re.I)


def bse_name(name: str) -> str:
    """A BSE scrip name with a legal form the 30-character cut broke put back whole.

    Only names at the cap are touched: a shorter name ending in "L" was written that way.
    Other cut words ("... Finance & Commo") cannot be restored safely and are left as is.
    """
    name = " ".join(name.split())
    match = CUT_LEGAL.search(name)
    if len(name) < BSE_NAME_CAP - 1 or not match:
        return name
    fragment = match.group(1)
    word = "Ltd" if fragment.lower() == "lt" else "Limited"
    return name[: match.start(1)] + (word.upper() if fragment.isupper() else word)


def plain(name: str) -> str:
    """The name without a trailing "Limited" or "Ltd", as people write it in headlines."""
    return LEGAL.sub("", " ".join(name.split())).strip(" ,.")


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return [
            {(k or "").strip(): (v or "").strip() for k, v in row.items()}
            for row in csv.DictReader(handle)
        ]


def nse_rows(path: Path) -> list[dict[str, str]]:
    # EQUITY_L.csv spells its headers with spaces, SME_EQUITY_L.csv with underscores.
    rows = [{k.replace("_", " "): v for k, v in r.items()} for r in read_csv(path)]
    if not rows or not {"SYMBOL", "NAME OF COMPANY", "ISIN NUMBER"} <= rows[0].keys():
        raise ValueError("not NSE's EQUITY_L.csv or SME_EQUITY_L.csv")
    return rows


def bse_rows(path: Path) -> list[dict[str, str]]:
    rows = read_csv(path)
    if not rows or not {"FinInstrmId", "ISIN", "FinInstrmNm"} <= rows[0].keys():
        raise ValueError("not BSE's equity scrip master or a UDiFF bhavcopy")
    # Company shares only: rows whose ISIN is an Indian company's (INE...); build() keeps
    # only equity shares (security code "01") unless NSE lists the ISIN. Debentures and
    # other paper ("07", ...), funds and ETFs (INF...) and partly paid lines (IN9...) are
    # not companies.
    for row in rows:
        row["FinInstrmNm"] = bse_name(row["FinInstrmNm"])
    if "SctyTpFlg" in rows[0]:
        # The scrip master: equity scrips (EQ; MF, DB and GS are funds and debt), active
        # or suspended. Its 1xxxxx codes with a "#" ticker repeat a main-board scrip
        # under a second settlement and are not the company's scrip code.
        return [
            r
            for r in rows
            if r["SctyTpFlg"].strip() == "EQ"
            and not r["TckrSymb"].endswith("#")
            and r["ISIN"].startswith("INE")
        ]
    if "FinInstrmTp" not in rows[0]:
        raise ValueError("not BSE's equity scrip master or a UDiFF bhavcopy")
    return [r for r in rows if r["FinInstrmTp"] == "STK" and r["ISIN"].startswith("INE")]


def equity_share(isin: str) -> bool:
    return isin.startswith("INE") and isin[7:9] == "01"


def existing_names(path: Path | None) -> dict[str, str]:
    """NSE symbol -> name of the entity that already lists it."""
    if path is None:
        return {}
    names = {}
    for item in json.loads(path.read_text(encoding="utf-8")):
        for listing in item.get("listings", []):
            if listing.get("venue") == "XNSE":
                names[listing["identifier"]] = item["name"]
    return names


def build(
    nse: list[dict[str, str]],
    bse: list[dict[str, str]],
    aliases: dict[str, list[str]],
    known: dict[str, str],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    by_isin: dict[str, dict[str, Any]] = {}
    conflicts: list[str] = []
    invalid: list[str] = []
    skipped_paper: list[str] = []
    truncated: list[str] = []
    for row in nse:
        isin, symbol, name = row["ISIN NUMBER"], row["SYMBOL"], row["NAME OF COMPANY"]
        if not ISIN.fullmatch(isin):
            invalid.append(f"XNSE {symbol}: {isin!r}")
            continue
        entry = by_isin.setdefault(isin, {"isin": isin, "nse": [], "bse": [], "names": []})
        entry["nse"].append(symbol)
        entry["names"].append(name)
    for row in bse:
        isin, code, name = row["ISIN"], row["FinInstrmId"], row["FinInstrmNm"]
        if not ISIN.fullmatch(isin) or not re.fullmatch(r"[0-9]{6}", code):
            invalid.append(f"XBOM {code}: {isin!r}")
            continue
        if isin not in by_isin and not equity_share(isin):
            skipped_paper.append(f"XBOM {code}: {name}")
            continue
        entry = by_isin.setdefault(isin, {"isin": isin, "nse": [], "bse": [], "names": []})
        if code not in entry["bse"]:
            entry["bse"].append(code)
        # BSE cuts long names short ("Shipping Corporation of India Land and Assets"
        # becomes a prefix). A cut-off name would be a wrong alias for another company.
        if not any(
            normalized_name(n).startswith(normalized_name(name) + " ") for n in entry["names"]
        ):
            entry["names"].append(name)
        else:
            truncated.append(f"XBOM {code}: {name}")
    seeds: list[dict[str, Any]] = []
    for isin in sorted(by_isin):
        entry = by_isin[isin]
        if len(entry["nse"]) > 1 or len(entry["bse"]) > 1:
            conflicts.append(f"{isin}: XNSE {entry['nse']} XBOM {entry['bse']}")
        # The NSE name reads naturally ("ABB India Limited"); BSE's is often upper case.
        exchange_name = entry["names"][0]
        name = next((known[s] for s in entry["nse"] if s in known), exchange_name)
        names: list[str] = []
        for candidate in (
            *entry["names"],
            *(plain(n) for n in entry["names"]),
            *(a for s in entry["nse"] for a in aliases.get(s, [])),
        ):
            key = normalized_name(candidate)
            if key and key != normalized_name(name) and key not in map(normalized_name, names):
                names.append(candidate)
        listings: list[dict[str, str]] = [
            {"identifier": s, "venue": "XNSE"} for s in sorted(entry["nse"])
        ]
        listings += [{"identifier": c, "venue": "XBOM"} for c in sorted(entry["bse"])]
        listings.append({"scheme": "isin", "identifier": isin})
        seed = {"name": name, "aliases": names, "listings": listings}
        InstrumentSeed.model_validate(seed)
        seeds.append(seed)
    seeds.sort(key=lambda s: (normalized_name(s["name"]), s["listings"][-1]["identifier"]))
    shared: dict[str, list[str]] = defaultdict(list)
    for seed in seeds:
        shared[normalized_name(seed["name"])].append(seed["listings"][-1]["identifier"])
    report = {
        "entities": len(seeds),
        "with_nse": sum(any(x.get("venue") == "XNSE" for x in s["listings"]) for s in seeds),
        "with_bse": sum(any(x.get("venue") == "XBOM" for x in s["listings"]) for s in seeds),
        "on_both": sum({x.get("venue") for x in s["listings"]} >= {"XNSE", "XBOM"} for s in seeds),
        "mappings": sum(len(s["listings"]) for s in seeds),
        "aliases": sum(len(s["aliases"]) for s in seeds),
        "kept_existing_names": sum(
            1 for s in seeds for x in s["listings"] if x.get("identifier") in known
        ),
        "isin_conflicts": conflicts,
        # Different ISINs whose names normalise the same: the seed merges them into one
        # entity (often the same company's partly paid or second line).
        "names_shared_by_isins": {k: v for k, v in sorted(shared.items()) if len(v) > 1},
        "invalid_rows": invalid,
        "bse_rows_not_equity_shares": len(skipped_paper),
        "bse_names_cut_short": truncated,
    }
    return seeds, report


def add_history(
    seeds: list[dict[str, Any]],
    nse: list[dict[str, str]],
    symbols: Path,
    names: Path,
    listed_on: date,
    others: list[dict[str, Any]],
) -> dict[str, Any]:
    """Add NSE's former symbols, dated, and former names to ``seeds``, and report on it.

    A former name that any other company bears now, or bore too, is left out: as an alias
    it would make both unresolvable. ``others`` are entities outside the list to respect.
    """
    holder = {
        listing["identifier"]: seed
        for seed in seeds
        for listing in seed["listings"]
        if listing.get("venue") == "XNSE"
    }
    found, report = histories(
        {row["SYMBOL"]: row["NAME OF COMPANY"] for row in nse if row["SYMBOL"] in holder},
        symbol_changes(symbols),
        name_changes(names),
        listed_on,
    )
    owners: dict[str, set[str]] = defaultdict(set)
    for item in (*seeds, *others):
        for name in (item["name"], *item.get("aliases", ())):
            for key in match_keys(name):
                owners[key].add(normalized_name(item["name"]))
    bearers = Counter(
        key
        for history in found.values()
        for key in {key for name in history.names for key in match_keys(name)}
    )
    shared: list[str] = []
    counts = Counter[str]()
    for symbol, history in found.items():
        seed = holder[symbol]
        own = normalized_name(seed["name"])
        for name in history.names:
            keys = match_keys(name)
            if any(owners[key] - {own} or bearers[key] > 1 for key in keys):
                shared.append(f"{symbol}: {name}")
                continue
            for alias in (name, plain(name)):
                if normalized_name(alias) not in map(
                    normalized_name, (seed["name"], *seed["aliases"])
                ):
                    seed["aliases"].append(alias)
                    counts["former_name_aliases"] += 1
        for period in history.periods:
            dates = {
                key: day.isoformat()
                for key, day in (("valid_from", period.valid_from), ("valid_to", period.valid_to))
                if day
            }
            if period.valid_to is None:
                for listing in seed["listings"]:
                    if listing.get("venue") == "XNSE" and listing["identifier"] == symbol:
                        listing.update(dates)
                counts["current_symbols_with_a_start"] += bool(dates)
            else:
                listing = {"identifier": period.symbol, "venue": "XNSE", **dates}
                seed["listings"].insert(-1, listing)  # the ISIN stays last
                counts["former_symbols"] += 1
        InstrumentSeed.model_validate(seed)
    return {**report, **counts, "former_names_shared": sorted(shared)}


def sample(seeds: list[dict[str, Any]], aliases: dict[str, list[str]]) -> list[dict[str, Any]]:
    """Every hand-aliased company plus the first 20 others: a small file for review."""

    def symbols(seed: dict[str, Any]) -> set[str]:
        return {x["identifier"] for x in seed["listings"] if x.get("venue") == "XNSE"}

    picked = [s for s in seeds if symbols(s) & aliases.keys()]
    picked += [s for s in seeds if s not in picked][:20]
    return sorted(picked, key=lambda s: normalized_name(s["name"]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--nse",
        type=Path,
        action="append",
        required=True,
        help="NSE EQUITY_L.csv or SME_EQUITY_L.csv (repeatable)",
    )
    parser.add_argument(
        "--bse", type=Path, action="append", required=True,
        help="BSE equity scrip master or UDiFF bhavcopy (repeatable)",
    )  # fmt: skip
    parser.add_argument(
        "--aliases", type=Path, default=ROOT / "data" / "instruments" / "india_aliases.json"
    )
    parser.add_argument(
        "--existing", type=Path, default=ROOT / "data" / "instruments" / "stockviz.json"
    )
    parser.add_argument("--symbol-changes", type=Path, help="NSE's symbolchange.csv")
    parser.add_argument("--name-changes", type=Path, help="NSE's namechange.csv")
    parser.add_argument(
        "--list-date", type=date.fromisoformat, help="the day of the equity lists, YYYY-MM-DD"
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sample", type=Path)
    args = parser.parse_args(argv)
    history = (args.symbol_changes, args.name_changes, args.list_date)
    if any(history) and not all(history):
        parser.error("--symbol-changes, --name-changes and --list-date go together")
    try:
        aliases: dict[str, list[str]] = {
            k: v
            for k, v in json.loads(args.aliases.read_text(encoding="utf-8")).items()
            if not k.startswith("_")
        }
        nse = [r for path in args.nse for r in nse_rows(path)]
        seeds, report = build(
            nse,
            [r for path in args.bse for r in bse_rows(path)],
            aliases,
            existing_names(args.existing),
        )
        if all(history):
            others = json.loads(args.existing.read_text(encoding="utf-8")) if args.existing else []
            report["history"] = add_history(seeds, nse, *history, others)
            report["mappings"] = sum(len(s["listings"]) for s in seeds)
            report["aliases"] = sum(len(s["aliases"]) for s in seeds)
    except (OSError, ValueError, KeyError) as exc:
        print(f"inputs rejected: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(seeds, indent=1, ensure_ascii=False) + "\n", "utf-8")
    if args.sample:
        args.sample.write_text(
            json.dumps(sample(seeds, aliases), indent=2, ensure_ascii=False) + "\n", "utf-8"
        )
    unknown = sorted(
        set(aliases) - {x for s in seeds for x in (y["identifier"] for y in s["listings"])}
    )
    print(json.dumps({**report, "alias_symbols_not_listed": unknown}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
