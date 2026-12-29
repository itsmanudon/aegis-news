"""Entity-level tone as Aegis's sentiment (N3g): one label per linked company per item.

Replaces the document-level FinBERT stage, which is non-commercial and off (N3a, N3e).
The model is one trained by the N3c harness (``aegis.intelligence.tone.train``) from a
licence-checked base. It is a local directory, never downloaded and never published: it
learned from SEntFiN, whose headlines are The Economic Times' text. The directory is
pinned by the SHA-256 of its weights, and its manifest's base must be one of ``BASES``
at the same revision, so a FinBERT fine-tune or a changed file is refused.

Off by default. It runs only when ``AEGIS_AI_SENTIMENT_ENABLED`` is true and
``AEGIS_AI_TONE_MODEL_DIR`` and ``AEGIS_AI_TONE_SHA256`` name a run that matches. The
input is the pair the harness trained on: the company's name, then the headline. Only
companies found in the headline or a filing's own company are scored; a company named
only in the body is left out, since the headline may say nothing about it.
"""

import asyncio
import importlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from threading import RLock
from typing import Any, Protocol

from aegis.domain.models import AnalysisResult, NewsDocument, SentimentResult
from aegis.intelligence.common import envelope, validate_document
from aegis.intelligence.config import ModelSpec
from aegis.intelligence.errors import (
    InvalidPrediction,
    ModelUnavailable,
    NoPredictions,
    StageDisabled,
)
from aegis.intelligence.tone.data import LABELS, file_sha256
from aegis.intelligence.tone.train import BASES

# Links scored for tone: the headline's own companies and a filing's company.
TONE_BASES = ("filing", "headline")
# Model names of entity tone analyses; the feed tells them from document-level sentiment.
TONE_MODEL_PREFIX = "aegis-tone/"
MAX_TOKENS = 64


@dataclass(frozen=True)
class ToneCard:
    """What a trained run is, read from its manifest and checked against the pins."""

    directory: Path
    base: str
    base_revision: str
    licence: str
    weights_sha256: str
    max_length: int
    test_macro_f1: float | None

    @property
    def spec(self) -> ModelSpec:
        # ``revision`` must be 40 hex characters: the first 40 of the weights' SHA-256.
        return ModelSpec(
            backend="transformers",
            model_name=f"{TONE_MODEL_PREFIX}{self.base}",
            revision=self.weights_sha256[:40],
            max_tokens=self.max_length,
        )


def load_card(directory: Path, expected_sha256: str) -> ToneCard:
    directory = directory.expanduser()
    manifest_path = directory / "manifest.json"
    weights = directory / "model" / "model.safetensors"
    if not manifest_path.is_file() or not weights.is_file():
        raise ModelUnavailable(f"{directory} is not a tone run (manifest.json, model/)")
    try:
        manifest = json.loads(manifest_path.read_text())
        name = str(manifest["base"]["name"])
        revision = str(manifest["base"]["revision"])
        if manifest.get("task") != "entity_tone":
            raise ModelUnavailable("the run is not an entity tone model")
        max_length = int(manifest.get("parameters", {}).get("max_length", MAX_TOKENS))
        f1 = manifest.get("test", {}).get("macro_f1")
    except (KeyError, TypeError, ValueError) as exc:
        raise ModelUnavailable("unreadable tone run manifest") from exc
    pin = BASES.get(name)
    if pin is None or pin.revision != revision:
        raise ModelUnavailable(
            f"{name}@{revision} is not a licence-checked base (docs/sentiment-candidates.md)"
        )
    digest = file_sha256(weights)
    if not expected_sha256 or digest != expected_sha256.strip().lower():
        raise ModelUnavailable("tone weights do not match AEGIS_AI_TONE_SHA256")
    return ToneCard(
        directory=directory,
        base=name,
        base_revision=revision,
        licence=pin.licence,
        weights_sha256=digest,
        max_length=max_length,
        test_macro_f1=None if f1 is None else float(f1),
    )


class ToneRuntime(Protocol):
    @property
    def metadata(self) -> dict[str, str]: ...

    def classify(self, pairs: Sequence[tuple[str, str]]) -> list[dict[str, float]]: ...


class LocalToneRuntime:
    """Loads the run's ``model/`` lazily, from disk only, and scores (entity, headline) pairs."""

    def __init__(self, card: ToneCard, device: str = "cpu") -> None:
        self.card = card
        self.device = device
        self._model: Any = None
        self._tokenizer: Any = None
        self._lock = RLock()

    @property
    def metadata(self) -> dict[str, str]:
        result = {}
        for package in ("transformers", "torch", "tokenizers"):
            try:
                result[package] = version(package)
            except PackageNotFoundError:
                result[package] = "uninstalled"
        return result

    def _load(self) -> None:
        if self._model is not None:
            return
        try:
            transformers = importlib.import_module("transformers")
            path = self.card.directory / "model"
            kwargs = {"local_files_only": True, "trust_remote_code": False}
            self._tokenizer = transformers.AutoTokenizer.from_pretrained(path, **kwargs)
            model = transformers.AutoModelForSequenceClassification.from_pretrained(
                path, use_safetensors=True, **kwargs
            )
            self._model = model.to(self.device).eval()
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            raise ModelUnavailable("tone model unavailable; install the local ML extras") from exc

    def classify(self, pairs: Sequence[tuple[str, str]]) -> list[dict[str, float]]:
        with self._lock:
            self._load()
            torch = importlib.import_module("torch")
            first, second = zip(*pairs, strict=True)
            encoded = self._tokenizer(
                list(first),
                list(second),
                truncation=True,
                max_length=self.card.max_length,
                padding=True,
                return_tensors="pt",
            ).to(self.device)
            with torch.no_grad():
                probabilities = self._model(**encoded).logits.softmax(-1).tolist()
            names = self._model.config.id2label
            return [
                {str(names[i]).lower(): float(p) for i, p in enumerate(row)}
                for row in probabilities
            ]


class EntityTone:
    def __init__(self, card: ToneCard, runtime: ToneRuntime | None = None) -> None:
        self.card = card
        self.spec = card.spec
        self.runtime = runtime or LocalToneRuntime(card)

    async def analyze_links(
        self, document: NewsDocument, links: Sequence[tuple[str, str]]
    ) -> AnalysisResult:
        """``links`` are (entity_id, name) pairs; one SentimentResult each."""
        validate_document(document)
        if not links:
            raise NoPredictions("no linked company in the headline or filing")
        started = datetime.now(UTC)
        pairs = [(name, document.title) for _, name in links]
        try:
            rows = await asyncio.to_thread(self.runtime.classify, pairs)
        except (ModelUnavailable, InvalidPrediction):
            raise
        except Exception as exc:
            raise InvalidPrediction("tone inference failed") from exc
        if len(rows) != len(links):
            raise InvalidPrediction("tone returned a different number of rows")
        outputs = []
        try:
            for (entity_id, _), row in zip(links, rows, strict=True):
                if set(row) != set(LABELS):
                    raise InvalidPrediction("tone labels do not match the harness labels")
                label = max(LABELS, key=lambda name: row[name])
                outputs.append(
                    SentimentResult(
                        label=label,
                        score=max(-1.0, min(1.0, row["positive"] - row["negative"])),
                        confidence=row[label],
                        entity_id=entity_id,
                    )
                )
        except (KeyError, TypeError, ValueError) as exc:
            raise InvalidPrediction("invalid tone prediction") from exc
        return envelope(
            document,
            self.spec,
            tuple(outputs),
            started,
            self.runtime.metadata,
            context={
                "task": "entity_tone",
                "input": "entity name, headline",
                "base": {"name": self.card.base, "revision": self.card.base_revision},
                "weights_sha256": self.card.weights_sha256,
                "entities": [entity_id for entity_id, _ in links],
            },
        )


class DisabledTone:
    """Entity tone switched off: the default until a trained run is configured."""

    async def analyze_links(
        self, document: NewsDocument, links: Sequence[tuple[str, str]]
    ) -> AnalysisResult:
        raise StageDisabled("entity tone is off (AEGIS_AI_TONE_MODEL_DIR, docs/tone-training.md)")


def tone(settings: Any) -> "EntityTone | DisabledTone":
    """The worker's tone provider from ``aegis.settings.Settings``."""
    return tone_from_settings(
        settings.ai_sentiment_enabled,
        settings.ai_tone_model_dir,
        settings.ai_tone_sha256,
        settings.ai_tone_device,
    )


def tone_from_settings(
    sentiment_enabled: bool, model_dir: Path | None, expected_sha256: str, device: str = "cpu"
) -> EntityTone | DisabledTone:
    """An EntityTone when sentiment is on and a run is configured; it fails fast on a bad run."""
    if not sentiment_enabled or model_dir is None:
        return DisabledTone()
    card = load_card(model_dir, expected_sha256)
    return EntityTone(card, LocalToneRuntime(card, device))
