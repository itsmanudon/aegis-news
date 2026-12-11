"""N3e: the light and full profiles' sentiment stage is off unless switched on."""

import asyncio

import pytest

from aegis.intelligence.config import profile
from aegis.intelligence.engine import build_engine
from aegis.intelligence.errors import StageDisabled
from aegis.intelligence.providers import DisabledSentiment, Sentiment
from aegis.settings import Settings


class NoRuntime:
    """A runtime that must never be called: building an engine loads nothing."""

    metadata: dict[str, str] = {}

    def predict(self, *args, **kwargs):
        raise AssertionError("no model may run")


def test_the_setting_is_off_by_default():
    assert Settings().ai_sentiment_enabled is False


@pytest.mark.parametrize("name", ["light", "full"])
def test_downloaded_sentiment_is_off_unless_enabled(name):
    engine = build_engine(name, runtime=NoRuntime())
    assert isinstance(engine.sentiment, DisabledSentiment)
    # The profile still records the model that would run.
    assert engine.sentiment.spec == profile(name).sentiment
    on = build_engine(name, runtime=NoRuntime(), sentiment_enabled=True)
    assert isinstance(on.sentiment, Sentiment)


def test_the_offline_lexicon_still_runs():
    assert isinstance(build_engine("offline").sentiment, Sentiment)


def test_a_disabled_stage_raises_stage_disabled(document):
    engine = build_engine("light", runtime=NoRuntime())
    with pytest.raises(StageDisabled):
        asyncio.run(engine.sentiment.analyze(document))


def test_the_worker_reports_disabled_even_when_strict(document):
    from types import SimpleNamespace

    from apps.worker.intelligence_activities import IntelligenceActivities

    persisted = []
    pipeline = SimpleNamespace(
        existing=lambda analysis_id: False,
        persist=lambda *args: persisted.append(args),
    )
    ingestion = SimpleNamespace(repository=SimpleNamespace(get_document=lambda _id: document))
    worker = IntelligenceActivities(
        ingestion, build_engine("light", runtime=NoRuntime()), pipeline, strict=True
    )
    outcome = asyncio.run(worker.analyze("sentiment", document.document_id, "run", "corr"))
    assert outcome == {"status": "disabled", "reason": "StageDisabled"}
    assert persisted == []
