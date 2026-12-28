"""NSE's symbol-change and name-change files, on made-up companies in NSE's format."""
# ruff: noqa: E501 -- exchange CSV rows are kept whole.

import json
from datetime import date
from pathlib import Path

import pytest

from aegis.entities.nse_changes import (
    NAME_COLUMNS,
    SYMBOL_COLUMNS,
    NameChange,
    Period,
    SymbolChange,
    former_names,
    histories,
    name_changes,
    read,
    symbol_changes,
    symbol_periods,
)
from aegis.entities.registry import InstrumentSeed
from scripts.india_instruments import main

FILES = Path("tests/fixtures/instruments")
SYMBOLS, NAMES = FILES / "symbolchange.csv", FILES / "namechange.csv"
LISTED_ON = date(2026, 12, 24)
CURRENT = {
    "ASHAFOODS": "Asha Foods Limited",
    "BANYAN": "Banyan Ventures Limited",
    "BTIL": "Birch Trading Limited",
    "CEDAR": "Cedar Works Limited",
    "DUNEPOWER": "Dune Power Limited",
    "ELM": "Elm Bank Limited",
    "FERN": "Fern Paper Limited",
}


@pytest.fixture
def found():
    return histories(CURRENT, symbol_changes(SYMBOLS), name_changes(NAMES), LISTED_ON)


def test_the_files_are_read_with_dates_and_repeats_dropped():
    rows = read(NAMES, NAME_COLUMNS)
    assert rows[0] == ("ASHAFOODS", "Asha Agro Limited", "ASHA FOODS LIMITED", date(2022, 3, 7))
    assert len(rows) == 6
    # A row that changes nothing is not a change.
    assert all(change.old != change.new for change in symbol_changes(SYMBOLS))
    with pytest.raises(ValueError, match="expected the columns"):
        read(NAMES, SYMBOL_COLUMNS)


def test_a_symbol_is_followed_back_and_its_first_start_stays_unknown(found):
    assert found[0]["ASHAFOODS"].periods == [
        Period("ASHAFOODS", date(2022, 3, 7), None),
        Period("ASHAAGRO", date(2009, 5, 14), date(2022, 3, 7)),
        Period("ASHAOIL", None, date(2009, 5, 14)),
    ]
    # Names listed under a former symbol are found too.
    assert found[0]["ASHAFOODS"].names == ["Asha Agro Limited", "Asha Oil Mills Ltd"]


def test_a_symbol_another_company_gave_up_has_an_unknown_start(found):
    assert found[0]["BANYAN"].periods == [
        Period("BANYAN", date(2010, 7, 26), None),
        Period("BTIL", None, date(2010, 7, 26)),
    ]
    assert found[0]["BTIL"].periods == [Period("BTIL", None, None)]


def test_a_symbol_held_twice_and_two_changes_in_one_day(found):
    assert found[0]["CEDAR"].periods == [
        Period("CEDAR", date(2016, 9, 9), None),
        Period("CEDARWORK", date(2012, 2, 3), date(2016, 9, 9)),
        Period("CEDAR", None, date(2012, 2, 3)),
    ]
    assert found[0]["DUNEPOWER"].periods == [
        Period("DUNEPOWER", date(2016, 9, 15), None),
        Period("DUNEA", None, date(2016, 9, 15)),
    ]


def test_changes_of_another_company_or_after_the_list_are_left_out(found):
    history, report = found
    # ELM's rows name another company, so neither its symbol nor its name is taken over.
    assert history["ELM"].periods == [Period("ELM", None, None)]
    assert history["ELM"].names == []
    assert report["symbol_changes_refused"] == ["ELMOLD -> ELM 2004-04-01: Someone Else Limited"]
    assert report["name_changes_refused"] == [
        "ELM 1996-07-04: Old Elm Holdings Limited -> Someone Else Limited"
    ]
    # The change of 28 Dec is later than the list of 24 Dec, which still has the old symbol.
    assert history["FERN"].periods == [Period("FERN", None, None)]
    # Delisted companies, funds and bonds have no row in the list to attach to.
    assert (report["symbol_changes"], report["symbol_changes_attached"]) == (11, 7)


def test_a_symbol_swapped_on_the_day_is_not_followed_into_the_other_company():
    day = date(2020, 1, 1)
    swap = [SymbolChange("New", "OLD", "KEPT", day), SymbolChange("Other", "KEPT", "ELSE", day)]
    assert symbol_periods("KEPT", swap)[0] == [Period("KEPT", None, None)]


def test_a_repeat_of_a_followed_name_change_does_not_stop_the_chain():
    names, left = former_names(
        "Corn Limited",
        [
            NameChange("C", "Bean Ltd", "Corn Limited", date(2018, 1, 5)),
            NameChange("C", "Bean Limited", "Corn Ltd", date(2018, 1, 2)),
            NameChange("C", "Aloe Limited", "Bean Limited", date(2001, 1, 1)),
        ],
    )
    assert (names, left) == (["Bean Ltd", "Aloe Limited"], [])


def test_the_generator_dates_former_symbols_and_skips_names_others_bear(tmp_path, capsys):
    head = "SYMBOL,NAME OF COMPANY, SERIES, DATE OF LISTING, PAID UP VALUE, MARKET LOT, ISIN NUMBER, FACE VALUE\n"
    (tmp_path / "nse.csv").write_text(
        head
        + "".join(
            f"{symbol},{name},EQ,01-JAN-2020,10,1,INE{number:03d}A01010,10\n"
            for number, (symbol, name) in enumerate(CURRENT.items(), start=1)
        )
    )
    (tmp_path / "bse.csv").write_text(
        "FinInstrmTp,FinInstrmId,ISIN,FinInstrmNm\nSTK,500001,INE001A01010,ASHA FOODS LTD\n"
    )
    (tmp_path / "none.json").write_text("{}")
    (tmp_path / "existing.json").write_text("[]")
    args = [
        "--nse", str(tmp_path / "nse.csv"),
        "--bse", str(tmp_path / "bse.csv"),
        "--aliases", str(tmp_path / "none.json"),
        "--existing", str(tmp_path / "existing.json"),
        "--output", str(tmp_path / "out.json"),
        "--symbol-changes", str(SYMBOLS),
        "--name-changes", str(NAMES),
    ]  # fmt: skip
    with pytest.raises(SystemExit):
        main(args)  # the day of the list is needed
    capsys.readouterr()
    assert main([*args, "--list-date", "2026-12-24"]) == 0
    report = json.loads(capsys.readouterr().out)
    seeds = {s["name"]: s for s in json.loads((tmp_path / "out.json").read_text())}
    for seed in seeds.values():
        InstrumentSeed.model_validate(seed)
    asha = seeds["Asha Foods Limited"]
    assert asha["listings"] == [
        {"identifier": "ASHAFOODS", "venue": "XNSE", "valid_from": "2022-03-07"},
        {"identifier": "500001", "venue": "XBOM"},
        {
            "identifier": "ASHAAGRO",
            "venue": "XNSE",
            "valid_from": "2009-05-14",
            "valid_to": "2022-03-07",
        },
        {"identifier": "ASHAOIL", "venue": "XNSE", "valid_to": "2009-05-14"},
        {"scheme": "isin", "identifier": "INE001A01010"},
    ]
    assert {"Asha Agro Limited", "Asha Agro", "Asha Oil Mills"} <= set(asha["aliases"])
    # Banyan was once called what another listed company is called now.
    assert seeds["Banyan Ventures Limited"]["aliases"] == ["Banyan Ventures"]
    assert report["history"]["former_names_shared"] == ["BANYAN: Birch Trading Limited"]
    assert report["history"]["former_symbols"] == 6
    assert report["mappings"] == sum(len(s["listings"]) for s in seeds.values())
