"""N3g: entity-level tone as Aegis's sentiment, off unless a pinned, checked run is set."""

import asyncio
import hashlib
import json
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from aegis.domain.models import AnalysisResult, EntityLinkResult, SentimentResult
from aegis.intelligence.engine import build_engine
from aegis.intelligence.errors import (
    InvalidPrediction,
    ModelUnavailable,
    NoPredictions,
    StageDisabled,
)
from aegis.intelligence.signals import V2_ANALYSES, feed_kind, signals, stored_types
from aegis.intelligence.tone.provider import (
    TONE_MODEL_PREFIX,
    DisabledTone,
    EntityTone,
    load_card,
    tone,
    tone_from_settings,
)
from aegis.intelligence.tone.train import BASES
from aegis.settings import Settings

BASE = "microsoft/deberta-v3-small"
ENT_A = "ent_00000000-0000-4000-8000-00000000000a"
ENT_B = "ent_00000000-0000-4000-8000-00000000000b"


def write_run(directory, base=BASE, revision=None, weights=b"weights", task="entity_tone"):
    (directory / "model").mkdir(parents=True)
    (directory / "model" / "model.safetensors").write_bytes(weights)
    manifest = {
        "task": task,
        "base": {"name": base, "revision": revision or BASES[BASE].revision, "licence": "mit"},
        "parameters": {"max_length": 64},
        "test": {"macro_f1": 0.8},
    }
    (directory / "manifest.json").write_text(json.dumps(manifest))
    return hashlib.sha256(weights).hexdigest()


class FakeRuntime:
    metadata = {"transformers": "test"}

    def __init__(self, rows=None):
        self.rows = rows
        self.pairs = None

    def classify(self, pairs):
        self.pairs = list(pairs)
        if self.rows is not None:
            return self.rows
        return [{"negative": 0.1, "neutral": 0.2, "positive": 0.7} for _ in pairs]


def test_a_checked_run_loads(tmp_path):
    sha = write_run(tmp_path)
    card = load_card(tmp_path, sha.upper())
    assert (card.base, card.licence, card.test_macro_f1) == (BASE, "mit", 0.8)
    assert card.spec.model_name == TONE_MODEL_PREFIX + BASE
    assert card.spec.revision == sha[:40]
    assert card.spec.max_tokens == 64


@pytest.mark.parametrize(
    ("base", "revision"),
    [("ProsusAI/finbert", "4556d13015211d73dccd3fdd39d39232506f3e43"), (BASE, "0" * 40)],
)
def test_an_unchecked_base_or_pin_is_refused(tmp_path, base, revision):
    sha = write_run(tmp_path, base=base, revision=revision)
    with pytest.raises(ModelUnavailable, match="licence-checked"):
        load_card(tmp_path, sha)


def test_changed_weights_are_refused(tmp_path):
    write_run(tmp_path)
    with pytest.raises(ModelUnavailable, match="do not match"):
        load_card(tmp_path, hashlib.sha256(b"other").hexdigest())
    with pytest.raises(ModelUnavailable, match="do not match"):
        load_card(tmp_path, "")


def test_a_directory_that_is_not_a_tone_run_is_refused(tmp_path):
    with pytest.raises(ModelUnavailable, match="not a tone run"):
        load_card(tmp_path, "")
    other = tmp_path / "other"
    sha = write_run(other, task="topics")
    with pytest.raises(ModelUnavailable, match="not an entity tone"):
        load_card(other, sha)


def test_tone_is_off_by_default(tmp_path):
    settings = Settings()
    assert settings.ai_tone_model_dir is None
    assert isinstance(tone(settings), DisabledTone)
    assert isinstance(build_engine("light").tone, DisabledTone)
    sha = write_run(tmp_path)
    # A configured run still needs sentiment switched on.
    assert isinstance(tone_from_settings(False, tmp_path, sha), DisabledTone)
    assert isinstance(tone_from_settings(True, tmp_path, sha), EntityTone)
    with pytest.raises(ModelUnavailable):
        tone_from_settings(True, tmp_path, "0" * 64)


def test_one_result_per_company_from_entity_and_headline(tmp_path, document):
    card = load_card(tmp_path, write_run(tmp_path))
    runtime = FakeRuntime()
    result = asyncio.run(
        EntityTone(card, runtime).analyze_links(document, [(ENT_A, "Acme"), (ENT_B, "Beta")])
    )
    assert runtime.pairs == [("Acme", document.title), ("Beta", document.title)]
    assert result.analysis_type == "sentiment"
    assert result.model_name == TONE_MODEL_PREFIX + BASE
    assert [(o.entity_id, o.label) for o in result.outputs] == [
        (ENT_A, "positive"),
        (ENT_B, "positive"),
    ]
    assert result.outputs[0].score == pytest.approx(0.6)
    assert result.outputs[0].confidence == pytest.approx(0.7)
    assert feed_kind(result) == "entity_tone"


def test_no_links_and_bad_rows_produce_no_analysis(tmp_path, document):
    card = load_card(tmp_path, write_run(tmp_path))
    with pytest.raises(NoPredictions):
        asyncio.run(EntityTone(card, FakeRuntime()).analyze_links(document, []))
    with pytest.raises(InvalidPrediction):
        asyncio.run(
            EntityTone(card, FakeRuntime([{"bullish": 1.0}])).analyze_links(
                document, [(ENT_A, "Acme")]
            )
        )
    with pytest.raises(InvalidPrediction):
        asyncio.run(EntityTone(card, FakeRuntime([])).analyze_links(document, [(ENT_A, "Acme")]))


def test_disabled_tone_raises_stage_disabled(document):
    with pytest.raises(StageDisabled):
        asyncio.run(DisabledTone().analyze_links(document, [(ENT_A, "Acme")]))


def test_the_worker_reports_disabled_tone_even_when_strict(document):
    from apps.worker.intelligence_activities import IntelligenceActivities

    persisted = []
    pipeline = SimpleNamespace(
        existing=lambda analysis_id: False,
        persist=lambda *args: persisted.append(args),
        tone_context=lambda *args: (document, [(ENT_A, "Acme")]),
    )
    ingestion = SimpleNamespace(repository=SimpleNamespace(get_document=lambda _id: document))
    worker = IntelligenceActivities(ingestion, build_engine("offline"), pipeline, strict=True)
    outcome = asyncio.run(worker.analyze("entity_tone", document.document_id, "run", "corr"))
    assert outcome == {"status": "disabled", "reason": "StageDisabled"}
    assert persisted == []
    assert "analyze_entity_tone" in {
        getattr(f, "__temporal_activity_definition").name for f in worker.registered()
    }


def analysis(document, kind, outputs, model="fixture"):
    when = datetime(2026, 12, 12, tzinfo=UTC)
    return AnalysisResult(
        analysis_id="ana_" + str(uuid.UUID(hashlib.sha256(model.encode()).hexdigest()[:32])),
        document_id=document.document_id,
        analysis_type=kind,
        provider="test",
        model_name=model,
        model_version="1",
        configuration_hash="0" * 64,
        created_at=when,
        available_at=when,
        outputs=outputs,
    )


def test_links_carry_entity_tone_and_ignore_document_sentiment(document):
    link = analysis(
        document,
        "entity_link",
        (
            EntityLinkResult(
                entity_id=ENT_A, relevance=90, basis="headline", method="headline_name", mentions=1
            ),
            EntityLinkResult(
                entity_id=ENT_B, relevance=30, basis="body", method="resolution", mentions=1
            ),
        ),
        "link",
    )
    lexicon = analysis(
        document,
        "sentiment",
        (SentimentResult(label="negative", score=-0.5, confidence=0.9),),
        "lexicon-sentiment",
    )
    toned = analysis(
        document,
        "sentiment",
        (SentimentResult(label="neutral", score=0.05, confidence=0.6, entity_id=ENT_A),),
        TONE_MODEL_PREFIX + BASE,
    )
    links, _, _ = signals([link, lexicon, toned], {ENT_A: "Acme"})
    assert links[0].sentiment is not None
    assert (links[0].sentiment.label, links[0].sentiment.model) == ("neutral", BASE)
    assert links[0].sentiment.analysis_id == toned.analysis_id
    assert links[1].sentiment is None
    # Without the tone analysis, the document-level lexicon gives no company a tone.
    links, _, _ = signals([link, lexicon], {})
    assert [item.sentiment for item in links] == [None, None]


def test_feed_kinds_map_to_stored_types():
    assert "entity_tone" in V2_ANALYSES and "sentiment" not in V2_ANALYSES
    assert "sentiment" in stored_types(V2_ANALYSES)
    assert stored_types(("topic", "sentiment")) == ("sentiment", "topic")
