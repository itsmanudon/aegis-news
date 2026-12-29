"""N3c: the tone harness's data, splits, guards and scores, on synthetic files only."""

import csv
import json

import pytest

from aegis.intelligence.tone import data
from aegis.intelligence.tone.data import (
    DataError,
    NotReviewed,
    ToneExample,
    pair,
    reviewed_sheet,
    sentfin,
    split,
    split_of,
    summary,
)
from aegis.intelligence.tone.metrics import scores
from aegis.intelligence.tone.train import BASES, REPO, RunError, check_base, check_out, main

SENTFIN_ROWS = [
    ("1", "Acme Steel posts record profit", "{'Acme Steel': 'positive'}", "5"),
    (
        "2",
        "Beta Bank slips as Gamma Motors gains",
        "{'Beta Bank': 'negative', 'Gamma Motors': 'positive'}",
        "7",
    ),
    ("3", "Delta Power to hold board meeting", "{'Delta Power': 'neutral'}", "6"),
]


def write_sentfin(path, rows=SENTFIN_ROWS):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["S No.", "Title", "Decisions", "Words"])
        writer.writerows(rows)
    return path


SHEET_FIELDS = ["item_id", "title", "company", "isin", "tone", "review"]


def write_sheet(path, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=SHEET_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in SHEET_FIELDS})
    return path


def test_sentfin_gives_one_example_per_entity(tmp_path):
    examples = sentfin(write_sentfin(tmp_path / "s.csv"))
    assert [(e.item_id, e.entity, e.label) for e in examples] == [
        ("SF-1", "Acme Steel", "positive"),
        ("SF-2", "Beta Bank", "negative"),
        ("SF-2", "Gamma Motors", "positive"),
        ("SF-3", "Delta Power", "neutral"),
    ]
    assert pair(examples[1]) == ("Beta Bank", "Beta Bank slips as Gamma Motors gains")


def test_unescaped_apostrophes_in_names_are_read():
    assert data.decisions("{'Sebi': 'neutral', 'Moody's': 'negative'}") == {
        "Sebi": "neutral",
        "Moody's": "negative",
    }
    with pytest.raises(DataError):
        data.decisions("{'Moody's': 'neutral', junk}")


@pytest.mark.parametrize(
    "decisions",
    ["not a dict", "{'X': 'bullish'}", "{}", "__import__('os')"],
)
def test_bad_sentfin_rows_are_refused(tmp_path, decisions):
    path = write_sentfin(tmp_path / "s.csv", [("1", "Headline", decisions, "1")])
    with pytest.raises(DataError):
        sentfin(path)


def test_splits_keep_an_item_together_and_are_stable():
    examples = [
        ToneExample("t", f"I{i}", f"Headline number {i}", entity, "neutral")
        for i in range(400)
        for entity in ("A", "B")
    ]
    parts = split(examples)
    for name, values in parts.items():
        assert all(split_of(e.group) == name for e in values)
    groups = {name: {e.group for e in values} for name, values in parts.items()}
    assert not (groups["train"] & groups["dev"]) and not (groups["train"] & groups["test"])
    assert 0.7 < len(parts["train"]) / len(examples) < 0.9
    # Case and spacing do not move an item to another split.
    assert split_of(data.normalise("Headline  NUMBER 3")) == split_of(examples[6].group)


def test_unreviewed_sheet_is_refused(tmp_path):
    """The N4 sheet before the owner's review: nothing trains or scores on it."""
    sheet = write_sheet(
        tmp_path / "labels.csv",
        [
            {
                "item_id": "IN-1",
                "title": "Acme wins order",
                "company": "Acme",
                "tone": "positive",
                "review": "ok",
            },
            {"item_id": "IN-2", "title": "Beta results", "company": "Beta", "tone": "neutral"},
        ],
    )
    with pytest.raises(NotReviewed, match="1 labelled rows are not reviewed"):
        reviewed_sheet(sheet)


def test_reviewed_sheet_keeps_ok_and_fixed_and_drops_the_rest(tmp_path):
    sheet = write_sheet(
        tmp_path / "labels.csv",
        [
            {
                "item_id": "IN-1",
                "title": "Acme wins order",
                "company": "Acme",
                "tone": "positive",
                "review": "ok",
            },
            {
                "item_id": "IN-2",
                "title": "Beta misses",
                "company": "Beta",
                "tone": "negative",
                "review": "fixed",
            },
            {
                "item_id": "IN-3",
                "title": "Gamma noise",
                "company": "Gamma",
                "tone": "neutral",
                "review": "drop",
            },
            {"item_id": "IN-4", "title": "Market wrap"},  # no company: not a tone row
        ],
    )
    assert [(e.item_id, e.label) for e in reviewed_sheet(sheet)] == [
        ("IN-1", "positive"),
        ("IN-2", "negative"),
    ]


def test_summary_has_counts_and_a_hash_but_no_text(tmp_path):
    examples = sentfin(write_sentfin(tmp_path / "s.csv"))
    result = summary(examples)
    assert result["examples"] == 4 and result["items"] == 3
    assert result["labels"] == {"negative": 1, "neutral": 1, "positive": 2}
    text = json.dumps(result)
    assert "Acme" not in text and "profit" not in text


def test_scores():
    result = scores(
        ["positive", "negative", "neutral", "neutral"],
        ["positive", "neutral", "neutral", "neutral"],
    )
    assert result["accuracy"] == 0.75
    assert result["per_class"]["negative"]["recall"] == 0.0
    assert result["per_class"]["neutral"]["precision"] == pytest.approx(0.6667)
    # Macro-F1 over classes present in gold: (1 + 0 + 0.8) / 3.
    assert result["macro_f1"] == pytest.approx(0.6, abs=1e-4)
    with pytest.raises(ValueError):
        scores(["positive"], ["bullish"])


def test_only_licence_checked_bases_are_allowed():
    assert check_base("microsoft/deberta-v3-base").licence == "mit"
    assert all(len(base.revision) == 40 for base in BASES.values())
    assert all(base.licence in ("mit", "apache-2.0") for base in BASES.values())
    for refused in ("ProsusAI/finbert", "tahp0604/finbert-sentfin", "yiyanghkust/finbert-tone"):
        with pytest.raises(RunError, match="not a licence-checked base"):
            check_base(refused)


def test_runs_are_written_outside_the_repository(tmp_path):
    with pytest.raises(RunError, match="inside the repository"):
        check_out(REPO / "data" / "tone-run")
    assert check_out(tmp_path / "run") == (tmp_path / "run").resolve()
    (tmp_path / "full").mkdir()
    (tmp_path / "full" / "x").write_text("")
    with pytest.raises(RunError, match="not empty"):
        check_out(tmp_path / "full")


def test_prepare_prints_counts_only(tmp_path, capsys):
    path = write_sentfin(tmp_path / "s.csv")
    assert main(["prepare", "--sentfin", str(path)]) == 0
    printed = capsys.readouterr().out
    counts = json.loads(printed)
    assert sum(part["examples"] for part in counts.values()) == 4
    assert "Acme" not in printed


def test_prepare_refuses_an_unreviewed_extra_sheet(tmp_path, capsys):
    path = write_sentfin(tmp_path / "s.csv")
    sheet = write_sheet(
        tmp_path / "labels.csv",
        [{"item_id": "IN-1", "title": "Acme", "company": "Acme", "tone": "positive"}],
    )
    assert main(["prepare", "--sentfin", str(path), "--extra", str(sheet)]) == 2
    assert "not reviewed" in capsys.readouterr().err


def test_report_drops_paths_and_keeps_scores(tmp_path, capsys):
    manifest = {
        "task": "entity_tone",
        "base": {"name": "microsoft/deberta-v3-small", "revision": "a36c", "licence": "mit"},
        "data": {
            "sentfin": {"path": "/Users/someone/aegis-data/sentfin/SEntFiN.csv", "sha256": "ab"},
            "extra": [],
            "seed": "n3",
            "splits": {"test": {"examples": 2}},
            "terms": "training only",
        },
        "parameters": {"epochs": 3},
        "test": {"macro_f1": 0.8},
        "resources": {"seconds": 1.0, "peak_device_bytes": 5, "peak_rss_bytes": 7},
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest))
    assert main(["report", str(path)]) == 0
    printed = capsys.readouterr().out
    run = json.loads(printed)["runs"][0]
    assert run["test"]["macro_f1"] == 0.8
    assert run["data"]["sentfin_sha256"] == "ab"
    assert run["resources"]["peak_rss_bytes"] == 7
    assert len(run["manifest_sha256"]) == 64
    assert "/Users/" not in printed and str(tmp_path) not in printed
