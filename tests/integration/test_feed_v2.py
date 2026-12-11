"""Read contract v2 (N3d): company links, India event and novelty; no sentiment."""
# ruff: noqa: F811 -- pytest imports the fixtures by name.

import pytest

from aegis.persistence.models import SourceRow
from tests.integration.test_feed import (  # noqa: F401
    FEED,
    analysis,
    at,
    corpus,
    docs,
    identity,
    ids,
    manifest,
    repository,
    seed_doc,
)

pytestmark = [pytest.mark.integration, pytest.mark.database]
FEED_V2 = "/api/v2/feed/documents"
ISIN = "INE000A01011"


def signals(session, doc, first):
    """entity_link, india_event and novelty analyses numbered from ``first``."""
    analysis(
        session,
        first,
        doc,
        "entity_link",
        at(9, 7),
        [
            {
                "result_type": "entity_link",
                "entity_id": identity("ent", 1),
                "isin": ISIN,
                "relevance": 90,
                "basis": "filing",
                "method": "scrip_code",
                "mentions": 3,
            },
            {
                "result_type": "entity_link",
                "entity_id": identity("ent", 2),
                "isin": None,
                "relevance": 40,
                "basis": "body",
                "method": "resolution",
                "mentions": 1,
            },
        ],
    )
    analysis(
        session,
        first + 1,
        doc,
        "india_event",
        at(9, 8),
        [
            {
                "result_type": "india_event",
                "label": "results",
                "confidence": 0.95,
                "rule": "exchange_feed",
                "category": "Financial Results",
            }
        ],
    )
    analysis(
        session,
        first + 2,
        doc,
        "novelty",
        at(9, 9),
        [
            {
                "result_type": "novelty",
                "cluster_id": identity("doc", doc),
                "earlier": 0,
                "novelty": 100,
            },
            {
                "result_type": "novelty",
                "entity_id": identity("ent", 1),
                "cluster_id": identity("doc", doc),
                "earlier": 1,
                "novelty": 50,
            },
        ],
    )


@pytest.fixture
def signed(corpus):
    client, repository = corpus
    with repository.sessions.begin() as session:
        signals(session, 1, 30)
        # A new run of document 1 signs the v1 analyses and the three new ones.
        manifest(session, 1, at(10), salt=2, analyses=(1, 2, 5, 6, 30, 31, 32))
    return client, repository


def test_v2_carries_links_event_and_novelty_and_no_sentiment(signed):
    client, _ = signed
    response = client.get(FEED_V2)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["meta"]["api_version"] == "v2"
    assert ids(payload) == docs(1, 2, 3, 5)
    first = payload["data"][0]
    types = [a["analysis_type"] for a in first["analyses"]]
    assert "sentiment" not in types
    assert types == ["topic", "entity_resolution", "entity_link", "india_event", "novelty"]
    assert first["links"] == [
        {
            "entity_id": identity("ent", 1),
            "canonical_name": "Atlas Labs",
            "isin": ISIN,
            "relevance": 90,
            "basis": "filing",
            "method": "scrip_code",
            "mentions": 3,
            "novelty": 50,
            "earlier": 1,
            "analysis_id": identity("ana", 30),
        },
        {
            "entity_id": identity("ent", 2),
            "canonical_name": "Unmapped Holdings",
            "isin": None,
            "relevance": 40,
            "basis": "body",
            "method": "resolution",
            "mentions": 1,
            "novelty": None,
            "earlier": None,
            "analysis_id": identity("ana", 30),
        },
    ]
    assert first["india_event"] == {
        "label": "results",
        "confidence": 0.95,
        "rule": "exchange_feed",
        "category": "Financial Results",
        "analysis_id": identity("ana", 31),
    }
    assert first["novelty"]["novelty"] == 100 and first["novelty"]["duplicate_of"] is None
    # Unscored documents carry empty v2 fields.
    second = payload["data"][1]
    assert (second["links"], second["india_event"], second["novelty"]) == ([], None, None)


def test_v1_is_unchanged(signed):
    client, _ = signed
    payload = client.get(FEED).json()
    assert payload["meta"]["api_version"] == "v1"
    first = payload["data"][0]
    assert "links" not in first
    assert [a["analysis_type"] for a in first["analyses"]] == [
        "topic",
        "sentiment",
        "entity_resolution",
    ]


def test_cursors_are_shared_between_v1_and_v2(signed):
    client, _ = signed
    v1 = client.get(FEED, params={"limit": 2}).json()
    v2 = client.get(FEED_V2, params={"limit": 2, "cursor": v1["resume_cursor"]}).json()
    assert ids(v2) == docs(3, 5)
    back = client.get(FEED, params={"cursor": v2["resume_cursor"]}).json()
    assert back["data"] == []


def test_publishers_on_hold_stay_out_of_v2(signed):
    client, repository = signed
    with repository.sessions.begin() as session:
        session.add(
            SourceRow(
                source_id=identity("src", 2),
                name="The Economic Times",
                kind="feed",
                url="https://economictimes.indiatimes.com/",
                created_at=at(1),
            )
        )
        session.flush()
        seed_doc(session, 6, at(7), at(13), source=2)
    assert ids(client.get(FEED_V2).json()) == docs(1, 2, 3, 5)


def test_document_intelligence_v2_drops_sentiment(signed):
    client, _ = signed
    v1 = client.get(f"/api/v1/documents/{identity('doc', 1)}/intelligence").json()
    assert "sentiment" in {a["analysis_type"] for a in v1["data"]["analyses"]}
    response = client.get(f"/api/v2/documents/{identity('doc', 1)}/intelligence")
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert response.json()["meta"]["api_version"] == "v2"
    assert "sentiment" not in {a["analysis_type"] for a in data["analyses"]}
    assert all(p.get("analysis_id") != identity("ana", 2) for p in data["provenance"])
    assert [link["isin"] for link in data["links"]] == [ISIN, None]
    assert data["india_event"]["label"] == "results"
    assert data["novelty"]["novelty"] == 100
