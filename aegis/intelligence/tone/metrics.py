"""Plain-Python scores for tone: accuracy, per-class precision/recall/F1, macro-F1."""

from collections.abc import Sequence
from typing import Any

from aegis.intelligence.tone.data import LABELS


def scores(gold: Sequence[str], predicted: Sequence[str]) -> dict[str, Any]:
    if len(gold) != len(predicted):
        raise ValueError("gold and predicted differ in length")
    if not gold:
        raise ValueError("nothing to score")
    confusion = {g: {p: 0 for p in LABELS} for g in LABELS}
    for g, p in zip(gold, predicted, strict=True):
        if g not in confusion or p not in confusion:
            raise ValueError(f"unknown label {g!r} or {p!r}")
        confusion[g][p] += 1
    per_class: dict[str, dict[str, float | int]] = {}
    for label in LABELS:
        tp = confusion[label][label]
        predicted_n = sum(confusion[g][label] for g in LABELS)
        support = sum(confusion[label].values())
        precision = tp / predicted_n if predicted_n else 0.0
        recall = tp / support if support else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[label] = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "support": support,
        }
    present = [label for label in LABELS if per_class[label]["support"]]
    macro = sum(float(per_class[label]["f1"]) for label in present) / len(present)
    correct = sum(confusion[label][label] for label in LABELS)
    return {
        "n": len(gold),
        "accuracy": round(correct / len(gold), 4),
        "macro_f1": round(macro, 4),
        "per_class": per_class,
        "confusion": confusion,
    }
