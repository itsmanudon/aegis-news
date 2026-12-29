"""Read contract v2's typed fields, built from a document's signed analyses (N3d).

``links`` come from ``entity_link``, with each company's novelty from ``novelty`` and its
tone from the entity tone model (N3g);
``india_event`` from ``india_event``; ``novelty`` from the document's own novelty row.
When analyses of one type from several runs are given, the latest (by ``available_at``,
then id) wins, so a consumer always sees one current answer per type.
"""

from collections.abc import Iterable, Mapping

from aegis.contracts.feed import FeedIndiaEvent, FeedLink, FeedNovelty, FeedTone
from aegis.domain.models import (
    AnalysisResult,
    EntityLinkResult,
    IndiaEventResult,
    NoveltyResult,
    SentimentResult,
)
from aegis.intelligence.tone.provider import TONE_MODEL_PREFIX

# Kinds v2 returns in ``analyses``. Document-level sentiment stays out: its models are
# non-commercial (docs/sentiment-licences.md). ``entity_tone`` is the N3 model's sentiment
# analysis, one result per company. Extraction and embeddings stay out as in v1.
V2_ANALYSES = ("topic", "entity_resolution", "entity_link", "india_event", "novelty", "entity_tone")


def is_entity_tone(value: AnalysisResult) -> bool:
    return value.analysis_type == "sentiment" and value.model_name.startswith(TONE_MODEL_PREFIX)


def feed_kind(value: AnalysisResult) -> str:
    """The kind the feed filters on: ``entity_tone`` for the N3 model, else the type."""
    return "entity_tone" if is_entity_tone(value) else value.analysis_type


def stored_types(kinds: Iterable[str]) -> tuple[str, ...]:
    """The stored analysis types behind feed kinds."""
    return tuple(sorted({"sentiment" if kind == "entity_tone" else kind for kind in kinds}))


def latest(analyses: Iterable[AnalysisResult]) -> dict[str, AnalysisResult]:
    chosen: dict[str, AnalysisResult] = {}
    for value in sorted(analyses, key=lambda a: (a.available_at, a.analysis_id)):
        chosen[feed_kind(value)] = value
    return chosen


def signals(
    analyses: Iterable[AnalysisResult], names: Mapping[str, str]
) -> tuple[tuple[FeedLink, ...], FeedIndiaEvent | None, FeedNovelty | None]:
    current = latest(analyses)
    per_entity: dict[str, NoveltyResult] = {}
    document_novelty: FeedNovelty | None = None
    if (scored := current.get("novelty")) is not None:
        for output in scored.outputs:
            if not isinstance(output, NoveltyResult):
                continue
            if output.entity_id is None:
                document_novelty = FeedNovelty(
                    cluster_id=output.cluster_id,
                    duplicate_of=output.duplicate_of,
                    similarity=output.similarity,
                    earlier=output.earlier,
                    novelty=output.novelty,
                    analysis_id=scored.analysis_id,
                )
            else:
                per_entity[str(output.entity_id)] = output
    tones: dict[str, tuple[SentimentResult, AnalysisResult]] = {}
    if (toned := current.get("entity_tone")) is not None:
        for output in toned.outputs:
            if isinstance(output, SentimentResult) and output.entity_id is not None:
                tones[str(output.entity_id)] = (output, toned)
    links: list[FeedLink] = []
    if (linked := current.get("entity_link")) is not None:
        for output in linked.outputs:
            if not isinstance(output, EntityLinkResult):
                continue
            entity = str(output.entity_id)
            novelty = per_entity.get(entity)
            tone = tones.get(entity)
            links.append(
                FeedLink(
                    entity_id=output.entity_id,
                    canonical_name=names.get(entity),
                    isin=output.isin,
                    relevance=output.relevance,
                    basis=output.basis,
                    method=output.method,
                    mentions=output.mentions,
                    novelty=novelty.novelty if novelty else None,
                    earlier=novelty.earlier if novelty else None,
                    analysis_id=linked.analysis_id,
                    available_at=linked.available_at,
                    sentiment=None
                    if tone is None or tone[0].label == "mixed"
                    else FeedTone(
                        label=tone[0].label,
                        score=tone[0].score,
                        confidence=tone[0].confidence,
                        model=tone[1].model_name.removeprefix(TONE_MODEL_PREFIX),
                        analysis_id=tone[1].analysis_id,
                    ),
                )
            )
    links.sort(key=lambda link: (-link.relevance, str(link.entity_id)))
    india_event: FeedIndiaEvent | None = None
    if (typed := current.get("india_event")) is not None:
        for output in typed.outputs:
            if isinstance(output, IndiaEventResult):
                india_event = FeedIndiaEvent(
                    label=output.label,
                    confidence=output.confidence,
                    rule=output.rule,
                    category=output.category,
                    analysis_id=typed.analysis_id,
                )
                break
    return tuple(links), india_event, document_novelty


def link_entity_ids(analyses: Iterable[AnalysisResult]) -> set[str]:
    return {
        str(output.entity_id)
        for value in analyses
        if value.analysis_type == "entity_link"
        for output in value.outputs
        if isinstance(output, EntityLinkResult)
    }
