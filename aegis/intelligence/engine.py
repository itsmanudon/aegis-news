"""Compose independent providers; callers may replace any frozen-port implementation."""

from dataclasses import dataclass, field

from aegis.intelligence.config import Profile, profile
from aegis.intelligence.interfaces import (
    EmbeddingProvider,
    EntityExtractor,
    EntityResolver,
    EntityToneAnalyzer,
    EventExtractor,
    SentimentAnalyzer,
    TopicClassifier,
)
from aegis.intelligence.local_runtime import LocalRuntime
from aegis.intelligence.providers import (
    DisabledSentiment,
    Embeddings,
    Entities,
    Events,
    Sentiment,
    Topics,
)
from aegis.intelligence.resolution import Resolver
from aegis.intelligence.runtime import BaselineRuntime, Runtime
from aegis.intelligence.tone.provider import DisabledTone


@dataclass(frozen=True)
class IntelligenceEngine:
    entities: EntityExtractor
    topics: TopicClassifier
    sentiment: SentimentAnalyzer
    embeddings: EmbeddingProvider
    resolver: EntityResolver
    events: EventExtractor
    # Entity-level tone (N3g); off unless a trained run is configured.
    tone: EntityToneAnalyzer = field(default_factory=DisabledTone)


def build_engine(
    resource_profile: str | Profile = "light",
    runtime: Runtime | None = None,
    sentiment_enabled: bool = False,
    tone: EntityToneAnalyzer | None = None,
) -> IntelligenceEngine:
    """``sentiment_enabled`` turns on a downloaded sentiment model. It is off by default:
    the light and full profiles' model is non-commercial (N3a), so their sentiment stage
    raises StageDisabled until N3 replaces it. The offline lexicon is Aegis's own and runs
    either way. ``tone`` is the entity-level model (N3g; tone_from_settings)."""
    specs = profile(resource_profile) if isinstance(resource_profile, str) else resource_profile
    sentiment_off = specs.sentiment.backend != "baseline" and not sentiment_enabled
    local = runtime or LocalRuntime()
    baseline = BaselineRuntime()

    def backend(name: str) -> Runtime:
        return runtime or (baseline if name == "baseline" else local)

    return IntelligenceEngine(
        entities=Entities(specs.ner, backend(specs.ner.backend)),
        topics=Topics(specs.topic, backend(specs.topic.backend)),
        sentiment=DisabledSentiment(specs.sentiment)
        if sentiment_off
        else Sentiment(specs.sentiment, backend(specs.sentiment.backend)),
        embeddings=Embeddings(specs.embedding, backend(specs.embedding.backend)),
        resolver=Resolver(),
        events=Events(specs.event, backend(specs.event.backend)),
        tone=tone or DisabledTone(),
    )
