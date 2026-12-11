# Entity-level tone: training harness (N3c)

Replaces the light/full profiles' sentiment model, `ProsusAI/finbert`, which is
non-commercial and switched off (N3a, N3e; `docs/sentiment-licences.md`). The task is
**one tone label (negative, neutral, positive) per company per item**, as in the N4 sheet.

Code: `aegis/intelligence/tone/` (`data.py`, `metrics.py`, `train.py`). Tests:
`tests/unit/test_tone_harness.py`, synthetic files only.

## Data

| Source | Where | Use |
| --- | --- | --- |
| SEntFiN 1.0, `SEntFiN.csv` from `pyRis/SEntFiN` at `eba43610fe3cb57a3e5773cd6c037da1f8992ad5` (SHA-256 `570af7ba…a92f`), with its MIT `LICENSE` | `~/aegis-data/sentfin/`, never in the repo | **Training only.** Its headlines are The Economic Times' text: nothing built from them (examples, splits, predictions, weights) is committed, shipped or published |
| Aegis's own label sheets, N4 format | `~/aegis-data/…` | Added to training with `--extra` once reviewed. `reviewed_sheet` refuses a sheet while any labelled row has an empty `review`, so the N4 set (274 unreviewed rows on 12 Dec) can neither train nor score a model before the owner's review |

SEntFiN on 12 Dec: 10,753 rows, 10,686 distinct headlines, 14,405 entity labels
(3,814 negative, 5,517 neutral, 5,074 positive). `Decisions` is a Python dict literal; 13 rows have an unescaped
apostrophe in a name (`'Moody's'`) and are read by a pattern that must match the whole
value. Not every entity is a company (`Market`, `Mid caps`); all are kept for training.

The split is by headline (normalised case and spacing), 80/10/10 from a SHA-256 of the
seed and the headline, so every entity of one headline, and repeated headlines, land in
one split. Seed `n3`:

| Split | Headlines | Labels | negative | neutral | positive |
| --- | --- | --- | --- | --- | --- |
| train | 8,435 | 11,369 | 2,978 | 4,363 | 4,028 |
| dev | 1,150 | 1,566 | 400 | 613 | 553 |
| test | 1,101 | 1,470 | 436 | 541 | 493 |

## Model input

A sentence pair: the entity name, then the headline. Bases are limited to the
licence-checked pins in `docs/sentiment-candidates.md` (`BASES` in `train.py`); anything
else, FinBERT included, is refused.

## Running

```sh
# counts and hashes only; base install is enough
python -m aegis.intelligence.tone.train prepare --sentfin ~/aegis-data/sentfin/SEntFiN.csv

# needs ml/models/requirements-local.txt (torch, transformers)
python -m aegis.intelligence.tone.train train --sentfin ~/aegis-data/sentfin/SEntFiN.csv \
    --base microsoft/deberta-v3-base --out ~/aegis-data/tone-runs/deberta-v3-base-1
```

`train` fine-tunes (AdamW, linear warm-up, 3 epochs by default), keeps the epoch with the
best dev macro-F1, saves it as safetensors, scores it once on the test split and writes
`manifest.json`: base and pin, data file hashes, split counts and fingerprints, parameters,
per-epoch dev scores, test scores and the environment. The manifest holds no text. The
output directory must be outside the repository and empty.

## Runs

First runs (N3f, 12 Dec 2026): `docs/evaluation/tone-runs-2026-12-12.md`. RoBERTa-base
0.8965 and DeBERTa-v3-small 0.8826 test macro-F1 on SEntFiN; nothing scored on N4.

## Not done yet

- Training runs in a separate environment (torch, transformers, sentencepiece,
  protobuf), not the repo's: `~/aegis-data/venvs/tone` on the Mac.
- Wiring a trained model into the `light`/`full` profiles, turning sentiment back on
  (`AEGIS_AI_SENTIMENT_ENABLED`) and adding sentiment to read contract v2.
- Scoring on Aegis's own labels: after the owner reviews N4.
