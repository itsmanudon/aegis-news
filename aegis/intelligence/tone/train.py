"""Train and evaluate an entity-level tone model (N3). Run locally, never in CI.

    python -m aegis.intelligence.tone.train prepare --sentfin ~/aegis-data/sentfin/SEntFiN.csv
    python -m aegis.intelligence.tone.train train --sentfin ... --base microsoft/deberta-v3-base \\
        --out ~/aegis-data/tone-runs/deberta-v3-base-1

``prepare`` loads and splits the data and prints counts (no text): it needs nothing beyond
the base install. ``train`` needs ml/models/requirements-local.txt. Bases are limited to the
licence-checked pins in docs/sentiment-candidates.md. Output goes outside the repository:
weights trained on SEntFiN learn from Economic Times headlines and are not published. The
run manifest holds counts, hashes and scores, never text.

Scoring is on SEntFiN's held-out split. ``--extra`` adds Aegis's own reviewed label sheets
to training; it refuses an unreviewed sheet, so the N4 set is not touched before the
owner's review.
"""

import argparse
import hashlib
import importlib
import json
import platform
import random
import resource
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from aegis.intelligence.tone.data import (
    LABELS,
    DataError,
    ToneExample,
    file_sha256,
    pair,
    reviewed_sheet,
    sentfin,
    split,
    summary,
)
from aegis.intelligence.tone.metrics import scores

REPO = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Base:
    revision: str
    licence: str


# docs/sentiment-candidates.md, checked 12 Dec 2026. Commercial use needs MIT, Apache-2.0
# or similar for the model and its base; re-check the card at the pin before adding one.
BASES = {
    "microsoft/deberta-v3-base": Base("8ccc9b6f36199bec6961081d44eb72fb3f7353f3", "mit"),
    "microsoft/deberta-v3-large": Base("64a8c8eab3e352a784c658aef62be1662607476f", "mit"),
    "microsoft/deberta-v3-small": Base("a36c739020e01763fe789b4b85e2df55d6180012", "mit"),
    "answerdotai/ModernBERT-base": Base("8949b909ec900327062f0ebf497f51aef5e6f0c8", "apache-2.0"),
    "answerdotai/ModernBERT-large": Base("45bb4654a4d5aaff24dd11d4781fa46d39bf8c13", "apache-2.0"),
    "FacebookAI/roberta-base": Base("e2da8e2f811d1448a5b465c236feacd80ffbac7b", "mit"),
    "FacebookAI/roberta-large": Base("722cf37b1afa9454edce342e7895e588b6ff1d59", "mit"),
    "distilbert/distilroberta-base": Base("fb53ab8802853c8e4fbdbcd0529f21fc6f459b2b", "apache-2.0"),
    "microsoft/mdeberta-v3-base": Base("a0484667b22365f84929a935b5e50a51f71f159d", "mit"),
    "FacebookAI/xlm-roberta-base": Base("e73636d4f797dec63c3081bb6ed5c7b0bb3f2089", "mit"),
}


class RunError(RuntimeError):
    pass


def check_base(name: str) -> Base:
    if name not in BASES:
        raise RunError(
            f"{name} is not a licence-checked base (docs/sentiment-candidates.md); "
            f"choose one of: {', '.join(sorted(BASES))}"
        )
    return BASES[name]


def check_out(out: Path, repo: Path = REPO) -> Path:
    out = out.expanduser().resolve()
    if out == repo or repo in out.parents:
        raise RunError(f"{out} is inside the repository; write runs to ~/aegis-data")
    if out.exists() and any(out.iterdir()):
        raise RunError(f"{out} is not empty")
    return out


def load(sentfin_path: Path, extra: Sequence[Path], seed: str) -> dict[str, list[ToneExample]]:
    """SEntFiN split by headline; reviewed Aegis sheets join the training split only."""
    parts = {str(name): values for name, values in split(sentfin(sentfin_path), seed).items()}
    for sheet in extra:
        parts["train"] = parts["train"] + reviewed_sheet(sheet)
    return parts


def describe(parts: dict[str, list[ToneExample]]) -> dict[str, object]:
    return {name: summary(values) for name, values in parts.items()}


def train(args: argparse.Namespace) -> dict[str, Any]:  # pragma: no cover - needs torch
    base = check_base(args.base)
    out = check_out(args.out)
    parts = load(args.sentfin, args.extra, args.seed)
    torch: Any = importlib.import_module("torch")
    transformers: Any = importlib.import_module("transformers")
    random.seed(args.seed)
    torch.manual_seed(int(hashlib.sha256(args.seed.encode()).hexdigest()[:8], 16))
    device = (
        "cuda"
        if torch.cuda.is_available()
        else ("mps" if torch.backends.mps.is_available() else "cpu")
    )
    tokenizer = transformers.AutoTokenizer.from_pretrained(args.base, revision=base.revision)
    model = transformers.AutoModelForSequenceClassification.from_pretrained(
        args.base,
        revision=base.revision,
        num_labels=len(LABELS),
        id2label=dict(enumerate(LABELS)),
        label2id={label: i for i, label in enumerate(LABELS)},
    ).to(device)

    def batches(examples: list[ToneExample], shuffle: bool) -> Any:
        order = list(range(len(examples)))
        if shuffle:
            random.shuffle(order)
        for start in range(0, len(order), args.batch_size):
            chunk = [examples[i] for i in order[start : start + args.batch_size]]
            first, second = zip(*(pair(e) for e in chunk), strict=True)
            encoded = tokenizer(
                list(first),
                list(second),
                truncation=True,
                max_length=args.max_length,
                padding=True,
                return_tensors="pt",
            ).to(device)
            labels = torch.tensor([LABELS.index(e.label) for e in chunk], device=device)
            yield encoded, labels

    def predict(examples: list[ToneExample]) -> list[str]:
        model.eval()
        found: list[str] = []
        with torch.no_grad():
            for encoded, _ in batches(examples, shuffle=False):
                found += [LABELS[i] for i in model(**encoded).logits.argmax(-1).tolist()]
        return found

    steps = args.epochs * -(-len(parts["train"]) // args.batch_size)
    optimiser = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)
    schedule = transformers.get_linear_schedule_with_warmup(optimiser, int(0.1 * steps), steps)
    history, best = [], -1.0
    started, peak_device = time.monotonic(), 0

    def device_bytes() -> int:
        if device == "mps":
            return int(torch.mps.driver_allocated_memory())
        if device == "cuda":
            return int(torch.cuda.max_memory_allocated())
        return 0

    for epoch in range(1, args.epochs + 1):
        model.train()
        for step, (encoded, labels) in enumerate(batches(parts["train"], shuffle=True)):
            loss = model(**encoded, labels=labels).loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimiser.step()
            schedule.step()
            optimiser.zero_grad()
            if step % 20 == 0:
                peak_device = max(peak_device, device_bytes())
        dev = scores([e.label for e in parts["dev"]], predict(parts["dev"]))
        history.append({"epoch": epoch, "dev": dev})
        if float(dev["macro_f1"]) > best:
            best = float(dev["macro_f1"])
            model.save_pretrained(out / "model", safe_serialization=True)
            tokenizer.save_pretrained(out / "model")
    model = transformers.AutoModelForSequenceClassification.from_pretrained(out / "model").to(
        device
    )
    test = scores([e.label for e in parts["test"]], predict(parts["test"]))
    peak_device = max(peak_device, device_bytes())
    manifest = {
        "task": "entity_tone",
        "created_at": datetime.now(UTC).isoformat(),
        "base": {"name": args.base, "revision": base.revision, "licence": base.licence},
        "data": {
            "sentfin": {"path": str(args.sentfin), "sha256": file_sha256(args.sentfin)},
            "extra": [{"path": str(p), "sha256": file_sha256(p)} for p in args.extra],
            "seed": args.seed,
            "splits": describe(parts),
            "terms": "SEntFiN headlines are Economic Times text: training only; weights "
            "and run files stay local and are not published",
        },
        "parameters": {
            "epochs": args.epochs,
            "batch_size": args.batch_size,
            "lr": args.lr,
            "max_length": args.max_length,
        },
        "history": history,
        "test": test,
        "environment": {
            "python": platform.python_version(),
            "torch": torch.__version__,
            "transformers": transformers.__version__,
            "device": device,
            "precision": "float32",
        },
        "resources": {
            "seconds": round(time.monotonic() - started, 1),
            # sampled every 20 steps: Metal driver allocation on MPS, peak allocation on CUDA
            "peak_device_bytes": peak_device,
            "peak_rss_bytes": rss_bytes(),
        },
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return manifest


def rss_bytes() -> int:
    """Peak resident set size of this process (ru_maxrss is bytes on macOS, KiB on Linux)."""
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(peak if sys.platform == "darwin" else peak * 1024)


SUMMARY_KEYS = ("task", "created_at", "base", "parameters", "history", "test", "environment")


def report(manifests: Sequence[Path]) -> dict[str, Any]:
    """A committable summary of run manifests: no paths and no text.

    Keeps the base pins, data hashes, split counts, parameters, scores and resources.
    """
    runs = []
    for path in manifests:
        manifest = json.loads(path.expanduser().read_text())
        run = {key: manifest[key] for key in SUMMARY_KEYS if key in manifest}
        data = manifest["data"]
        run["data"] = {
            "sentfin_sha256": data["sentfin"]["sha256"],
            "extra_sha256": [item["sha256"] for item in data.get("extra", [])],
            "seed": data["seed"],
            "splits": data["splits"],
        }
        if "resources" in manifest:
            run["resources"] = manifest["resources"]
        run["manifest_sha256"] = file_sha256(path.expanduser())
        runs.append(run)
    return {"runs": runs}


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = root.add_subparsers(dest="command", required=True)
    for name in ("prepare", "train"):
        command = commands.add_parser(name)
        command.add_argument("--sentfin", type=Path, required=True)
        command.add_argument("--extra", type=Path, action="append", default=[])
        command.add_argument("--seed", default="n3")
    run = commands.choices["train"]
    run.add_argument("--base", required=True)
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--epochs", type=int, default=3)
    run.add_argument("--batch-size", type=int, default=16)
    run.add_argument("--lr", type=float, default=2e-5)
    run.add_argument("--max-length", type=int, default=96)
    summary_command = commands.add_parser("report")
    summary_command.add_argument("manifests", type=Path, nargs="+")
    return root


def main(argv: Sequence[str] | None = None) -> int:
    args = parser().parse_args(argv)
    result: dict[str, Any]
    try:
        if args.command == "report":
            result = report(args.manifests)
        elif args.command == "prepare":
            result = describe(load(args.sentfin, args.extra, args.seed))
        else:  # pragma: no cover - needs torch
            result = {"test": train(args)["test"], "out": str(args.out)}
    except (DataError, RunError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
