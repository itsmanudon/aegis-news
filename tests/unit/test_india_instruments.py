"""The Indian company seed generator (N1), on tiny exchange-file fixtures."""
# ruff: noqa: E501 -- exchange CSV rows are kept whole.

import json

from aegis.entities.registry import InstrumentSeed
from scripts.india_instruments import bse_name, main, plain

NSE = """SYMBOL,NAME OF COMPANY, SERIES, DATE OF LISTING, PAID UP VALUE, MARKET LOT, ISIN NUMBER, FACE VALUE
RELIANCE,Reliance Industries Limited,EQ,29-NOV-1995,10,1,INE002A01018,10
ADANIENT,Adani Enterprises Limited,EQ,04-JUN-2001,1,1,INE423A01024,1
NSEONLY,Nse Only Ltd.,BE,01-JAN-2020,10,1,INE999Z01011,10
"""
BSE_HEAD = (
    "TradDt,BizDt,Sgmt,Src,FinInstrmTp,FinInstrmId,ISIN,TckrSymb,SctySrs,XpryDt,"
    "FininstrmActlXpryDt,StrkPric,OptnTp,FinInstrmNm,OpnPric\n"
)
BSE = BSE_HEAD + "\n".join(
    [
        "2026-12-10,2026-12-10,CM,BSE,STK,500325,INE002A01018,RELIANCE,A,,,,,RELIANCE INDUSTRIES LTD.,1",
        "2026-12-10,2026-12-10,CM,BSE,STK,512599,INE423A01024,ADANIENT,A,,,,,ADANI ENTERPRISES LTD.,1",
        "2026-12-10,2026-12-10,CM,BSE,STK,543210,INE888Y01012,BSEONLY,X,,,,,BSE ONLY INDUSTRIES LTD,1",
        "2026-12-10,2026-12-10,CM,BSE,STK,975000,INE06WU07064,LIFL,F,,,,,LIFL 10.50 02.09.29 PVT,1",
        "2026-12-10,2026-12-10,CM,BSE,STK,590001,INF204K01XZ7,ETF,E,,,,,SOME ETF,1",
    ]
)


def test_plain_drops_legal_form():
    assert plain("Nse Only Ltd.") == "Nse Only"
    assert plain("Reliance Industries Limited") == "Reliance Industries"
    assert plain("Limited Brands Inc") == "Limited Brands Inc"


def test_generator_joins_on_isin_keeps_existing_names_and_is_reproducible(tmp_path, capsys):
    (tmp_path / "nse.csv").write_text(NSE)
    (tmp_path / "bse.csv").write_text(BSE)
    (tmp_path / "aliases.json").write_text(json.dumps({"_comment": "x", "RELIANCE": ["RIL"]}))
    (tmp_path / "existing.json").write_text(
        json.dumps(
            [
                {
                    "name": "Adani Enterprises",
                    "listings": [{"identifier": "ADANIENT", "venue": "XNSE"}],
                }
            ]
        )
    )
    args = [
        "--nse", str(tmp_path / "nse.csv"),
        "--bse", str(tmp_path / "bse.csv"),
        "--aliases", str(tmp_path / "aliases.json"),
        "--existing", str(tmp_path / "existing.json"),
        "--output", str(tmp_path / "out.json"),
    ]  # fmt: skip
    assert main(args) == 0
    report = json.loads(capsys.readouterr().out)
    first = (tmp_path / "out.json").read_text()
    assert main(args) == 0
    assert (tmp_path / "out.json").read_text() == first
    seeds = {s["name"]: s for s in json.loads(first)}
    for seed in seeds.values():
        InstrumentSeed.model_validate(seed)
    assert set(seeds) == {
        "Adani Enterprises",
        "BSE ONLY INDUSTRIES LTD",
        "Nse Only Ltd.",
        "Reliance Industries Limited",
    }
    reliance = seeds["Reliance Industries Limited"]
    assert reliance["listings"] == [
        {"identifier": "RELIANCE", "venue": "XNSE"},
        {"identifier": "500325", "venue": "XBOM"},
        {"scheme": "isin", "identifier": "INE002A01018"},
    ]
    assert reliance["aliases"] == ["RELIANCE INDUSTRIES LTD.", "Reliance Industries", "RIL"]
    adani = seeds["Adani Enterprises"]
    assert "Adani Enterprises Limited" in adani["aliases"]
    assert {"identifier": "512599", "venue": "XBOM"} in adani["listings"]
    assert report["entities"] == 4 and report["on_both"] == 2
    assert report["bse_rows_not_equity_shares"] == 1  # the debenture; the ETF is not STK-INE
    assert report["isin_conflicts"] == [] and report["kept_existing_names"] == 1


def test_generator_rejects_the_wrong_file(tmp_path):
    (tmp_path / "bse.csv").write_text(BSE)
    assert (
        main(
            ["--nse", str(tmp_path / "bse.csv"), "--bse", str(tmp_path / "bse.csv"),
             "--output", str(tmp_path / "out.json")]
        )
        == 2
    )  # fmt: skip


def test_a_name_bse_cut_short_is_not_an_alias(tmp_path, capsys):
    (tmp_path / "nse.csv").write_text(
        NSE.splitlines()[0]
        + "\nSCILAL,Shipping Corporation of India Land and Assets Limited,EQ,x,10,1,INE0PB301013,10\n"
    )
    (tmp_path / "bse.csv").write_text(
        BSE_HEAD
        + "2026-12-10,2026-12-10,CM,BSE,STK,544142,INE0PB301013,SCILAL,A,,,,,SHIPPING CORPORATION OF INDIA,1"
    )
    (tmp_path / "none.json").write_text("{}")
    (tmp_path / "empty.json").write_text("[]")
    assert main(
        ["--nse", str(tmp_path / "nse.csv"), "--bse", str(tmp_path / "bse.csv"),
         "--aliases", str(tmp_path / "none.json"), "--existing", str(tmp_path / "empty.json"),
         "--output", str(tmp_path / "out.json")]
    ) == 0  # fmt: skip
    report = json.loads(capsys.readouterr().out)
    (seed,) = json.loads((tmp_path / "out.json").read_text())
    assert seed["aliases"] == ["Shipping Corporation of India Land and Assets"]
    assert report["bse_names_cut_short"] == ["XBOM 544142: SHIPPING CORPORATION OF INDIA"]


def test_bse_names_cut_inside_the_legal_form_are_put_back():
    assert bse_name("Sarda Energy & Minerals Limite") == "Sarda Energy & Minerals Limited"
    assert bse_name("BHARAT PETROLEUM CORPORATION L") == "BHARAT PETROLEUM CORPORATION LIMITED"
    assert bse_name("Himadri Speciality Chemical Lt") == "Himadri Speciality Chemical Ltd"
    # Not at the 30-character cap: written that way, left alone.
    assert bse_name("Shree L") == "Shree L"
    # A cut elsewhere cannot be restored; only spacing is tidied.
    assert bse_name("Bharat Bhushan Finance & Commo ") == "Bharat Bhushan Finance & Commo"


SCRIP_MASTER = (
    "FinInstrmId,TckrSymb,SctySrs,FinInstrmNm,ISIN,NewBrdLotQty,ParVal,SctyTpFlg,Sts\n"
    "500325,RELIANCE,A,RELIANCE INDUSTRIES LTD.,INE002A01018,1,1000,EQ,A\n"
    "100325,RELIANCE#,A,Reliance Industries Ltd.,INE002A01018,1,1000,EQ,A\n"
    "531628,WEAGRO,X,WEAGRO LIMITED,INE173E01019,1,1000,EQ,S\n"
    "975000,LIFL,F,LIFL 10.50 02.09.29 PVT,INE06WU07064,1,100000,DB,A\n"
    "590001,ETF,E,SOME ETF,INF204K01XZ7,1,100,MF,A\n"
    "890144,TATASTEELPP,A,TATA STEEL LIMITED,IN9081A01010,1,100,EQ,S\n"
)
SME = """SYMBOL,NAME_OF_COMPANY,SERIES,DATE_OF_LISTING,PAID_UP_VALUE,ISIN_NUMBER,FACE_VALUE,
MASON,Mason Infratech Limited,ST,01-Jan-25,10,INE0ABC01011,10,
"""


def test_generator_reads_the_bse_scrip_master_and_nse_sme_list(tmp_path, capsys):
    (tmp_path / "nse.csv").write_text(NSE)
    (tmp_path / "sme.csv").write_text(SME)
    (tmp_path / "scrip.csv").write_text(SCRIP_MASTER)
    (tmp_path / "aliases.json").write_text("{}")
    (tmp_path / "existing.json").write_text("[]")
    args = [
        "--nse", str(tmp_path / "nse.csv"), "--nse", str(tmp_path / "sme.csv"),
        "--bse", str(tmp_path / "scrip.csv"),
        "--aliases", str(tmp_path / "aliases.json"),
        "--existing", str(tmp_path / "existing.json"),
        "--output", str(tmp_path / "out.json"),
    ]  # fmt: skip
    assert main(args) == 0
    capsys.readouterr()
    seeds = {s["name"]: s for s in json.loads((tmp_path / "out.json").read_text())}
    # Suspended scrips are kept (they still file); the "#" repeat, debt, funds and the
    # partly paid IN9 line are not companies' scrip codes.
    assert set(seeds) == {
        "Adani Enterprises Limited",
        "Mason Infratech Limited",
        "Nse Only Ltd.",
        "Reliance Industries Limited",
        "WEAGRO LIMITED",
    }
    assert {"identifier": "500325", "venue": "XBOM"} in seeds["Reliance Industries Limited"][
        "listings"
    ]
    assert {"identifier": "100325", "venue": "XBOM"} not in seeds["Reliance Industries Limited"][
        "listings"
    ]
    assert seeds["Mason Infratech Limited"]["listings"][0] == {
        "identifier": "MASON",
        "venue": "XNSE",
    }
