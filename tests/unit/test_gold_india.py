"""The Indian test-set tool (N4): selection and the sheet check, on made-up items."""

from pathlib import Path

from scripts.gold_india import COLUMNS, Item, band, check, main, read, rows, select


def filing(
    n: int, filer: str, source: str = "BSE", feed: str = "announcements", hour: str = "10"
) -> Item:
    return Item(
        document_id=f"f{n:03d}",
        source=source,
        seen_at=f"2026-12-11T{hour}:00:00+00:00",
        published_at="",
        title=f"{filer}: notice {n}",
        text=f"{filer}: notice {n} body",
        feed=feed,
        filer=filer,
        event_type="routine",
    )


def headline(n: int, title: str) -> Item:
    return Item(
        document_id=f"h{n:03d}",
        source="The Hindu BusinessLine",
        seen_at="2026-12-11T09:00:00+00:00",
        published_at="2026-12-11T08:00:00+00:00",
        title=title,
        text=title + ". Body text.",
        event_type="other",
        links=[{"company": "Infosys", "isin": "INE009A01021", "relevance": 92}],
    )


def test_band_follows_the_linker_scores():
    assert [band(r) for r in (100, 90, 89, 75, 74, 0)] == [
        "primary",
        "primary",
        "secondary",
        "secondary",
        "mention",
        "mention",
    ]


def test_select_keeps_distinct_headlines_and_caps_each_filer():
    items = [
        headline(1, "Infosys gains 2%"),
        headline(2, "INFOSYS gains 2%!"),
        headline(3, "Gold slips"),
    ]
    items += [filing(i, "Sammaan Capital") for i in range(10)]
    items += [
        filing(20 + i, f"Company {i}", source="National Stock Exchange of India") for i in range(3)
    ]
    chosen = select(items, size=10)
    titles = [i.title for i in chosen if i.kind == "headline"]
    assert len(titles) == 2  # the two Infosys titles differ only in case and punctuation
    filers = [i.filer for i in chosen if i.kind == "filing"]
    assert filers.count("Sammaan Capital") == 2
    assert {i.source for i in chosen if i.kind == "filing"} == {
        "BSE",
        "National Stock Exchange of India",
    }
    assert select(list(reversed(items)), size=10) == chosen  # order of input does not matter


def test_rows_prefill_one_row_per_company():
    records = rows([headline(1, "Infosys gains 2%"), filing(1, "Nobody Ltd")])
    assert [r["item_id"] for r in records] == ["IN-001", "IN-002"]
    assert records[0]["isin"] == "INE009A01021"
    assert records[0]["relevance_band"] == "primary"
    assert records[0]["tone"] == ""
    assert records[1]["company"] == ""
    # A fresh draft is not a label set: the blank tone must be filled in first.
    assert check(records) == ["line 2 (IN-001): tone ''"]


def labelled(**changes: str) -> dict[str, str]:
    row = dict.fromkeys(COLUMNS, "") | {
        "item_id": "IN-001",
        "document_id": "d1",
        "kind": "headline",
        "event_type": "other",
        "company": "Infosys",
        "isin": "INE009A01021",
        "relevance_band": "primary",
        "tone": "negative",
        "confidence": "high",
    }
    return row | changes


def test_check_accepts_a_well_formed_sheet():
    second = labelled(
        company="NVIDIA Corporation", isin="", relevance_band="mention", tone="neutral"
    )
    assert check([labelled(), second], isins={"INE009A01021"}) == []


def test_check_reports_each_structural_problem():
    problems = check(
        [
            labelled(event_type="earnings"),
            labelled(item_id="IN-002", document_id="d2", isin="INE00000000X"),
            labelled(item_id="IN-003", document_id="d3", isin="INE002A01018"),
            labelled(item_id="IN-004", document_id="d4", tone="bullish"),
            labelled(item_id="IN-005", document_id="d5", company="", isin="", tone="neutral"),
            labelled(item_id="IN-006", document_id="d6", review="maybe"),
            labelled(item_id="IN-006", document_id="d7", company="TCS", isin=""),
        ],
        isins={"INE009A01021"},
    )
    text = "\n".join(problems)
    for expected in (
        "event_type 'earnings'",
        "is not an ISIN",
        "INE002A01018 is not in the company list",
        "tone 'bullish'",
        "band or tone without company",
        "review 'maybe'",
        "one item_id, two documents",
    ):
        assert expected in text


def test_check_flags_duplicates_and_missing_reviews():
    problems = check([labelled(), labelled()], reviewed=True)
    assert any("company listed twice" in p for p in problems)
    assert any("not reviewed" in p for p in problems)
    assert check([labelled(review="ok")], reviewed=True) == []


def test_template_is_the_header_only(tmp_path: Path):
    out = tmp_path / "template.csv"
    assert main(["template", "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8").strip() == ",".join(COLUMNS)
    assert read(out) == []


def test_committed_template_matches_the_tool():
    template = Path(__file__).parents[2] / "data" / "evaluation" / "gold_india_template.csv"
    assert template.read_text(encoding="utf-8").strip() == ",".join(COLUMNS)
