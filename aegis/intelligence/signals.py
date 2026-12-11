"""Read contract v2's typed fields, built from a document's signed analyses (N3d).

``links`` come from ``entity_link``, with each company's novelty from ``novelty``;
``india_event`` from ``india_event``; ``novelty`` from the document's own novelty row.
When analyses of one type from several runs are given, the latest (by ``available_at``,
then id) wins, so a consumer always sees one current answer per type.
"""

from collections.abc import Iterable, Mapping

from aegis.contracts.feed import FeedIndiaEvent, FeedLink, FeedNovelty
from aegis.domain.models import AnalysisResult, EntityLinkResult, IndiaEventResult, NoveltyResult

# Types v2 returns in ``analyses``. Sentiment is left out until the N3 model exists
# (docs/sentiment-licences.md); extraction and embeddings stay out as in v1.
V2_ANALYSES = ("topic", "entity_resolution", "entity_link", "india_event", "novelty")


def latest(analyses: Iterable[AnalysisResult]) -> dict[str, AnalysisResult]:
    chosen: dict[str, AnalysisResult] = {}
    for value in sorted(analyses, key=lambda a: (a.available_at, a.analysis_id)):
        chosen[value.analysis_type] = value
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
    links: list[FeedLink] = []
    if (linked := current.get("entity_link")) is not None:
        for output in linked.outputs:
            if not isinstance(output, EntityLinkResult):
                continue
            entity = str(output.entity_id)
            novelty = per_entity.get(entity)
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
