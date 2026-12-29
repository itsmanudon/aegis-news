"""Every signed run of a document stays readable, with its times (issue #13)."""
# ruff: noqa: F811 -- pytest imports the fixtures by name.

from datetime import datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from aegis.jobs.withdraw import withdraw
from aegis.persistence.models import DocumentRow, SourceRow
from aegis.security.auth import TokenValidator
from aegis.settings import Settings
from apps.api.main import create_app
from tests.ingestion.test_pipeline import repository, source, submission  # noqa: F401
from tests.integration.test_feed import (  # noqa: F401
    BODY,
    EVIDENCE,
    analysis,
    at,
    corpus,
    identity,
    manifest,
    seed_doc,
)
from tests.integration.test_feed_v2 import FEED_V2, tone
from tests.integration.test_feed_v2 import signals as add_signals
from tests.integration.test_mvp import integrated, processed  # noqa: F401

pytestmark = [pytest.mark.integration, pytest.mark.database]
RUNS = "/api/v2/documents/{}/runs"
DOC = identity("doc", 1)


def link(entity, relevance):
    return {
        "result_type": "entity_link",
        "entity_id": identity("ent", entity),
        "isin": None,
        "relevance": relevance,
        "basis": "headline",
        "method": "headline_name",
        "mentions": 1,
    }


@pytest.fixture
def rerun(corpus):
    """Document 1 signed on day 10, then on day 20 with links, then on day 30 with others."""
    client, repository = corpus
    with repository.sessions.begin() as session:
        add_signals(session, 1, 30)
        tone(session, 33, 1)
        manifest(session, 1, at(20), salt=1, analyses=(1, 2, 3, 4, 5, 6, 30, 31, 32, 33))
        # A company added to the list later: the old headline links to it from day 29.
        analysis(session, 40, 1, "entity_link", at(29), [link(2, 100)])
        manifest(session, 1, at(30), salt=2, analyses=(1, 40))
        session.execute(
            update(DocumentRow).where(DocumentRow.document_id == DOC).values(last_signed_at=at(30))
        )
    return client, repository


def analysis_ids(run):
    return [a["analysis_id"] for a in run["analyses"]]


def test_each_run_keeps_its_own_analyses_links_and_times(rerun):
    client, _ = rerun
    response = client.get(RUNS.format(DOC))
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["meta"]["api_version"] == "v2" and payload["withdrawal"] is None
    first, second, third = payload["data"]
    assert [run["manifest"]["signed_at"] for run in payload["data"]] == [
        "2026-01-10T00:00:00Z",
        "2026-01-20T00:00:00Z",
        "2026-01-30T00:00:00Z",
    ]
    # Kinds are v2's: no document-level sentiment (2), embedding (3) or extraction (4, 6),
    # and no analysis that no run signed (7).
    assert analysis_ids(first) == [identity("ana", n) for n in (1, 5)]
    assert analysis_ids(second) == [identity("ana", n) for n in (1, 5, 30, 31, 32, 33)]
    assert analysis_ids(third) == [identity("ana", n) for n in (1, 40)]
    assert (first["links"], first["india_event"], first["novelty"]) == ([], None, None)
    assert [row["entity_id"] for row in second["links"]] == [identity("ent", n) for n in (1, 2)]
    assert {row["available_at"] for row in second["links"]} == {"2026-01-09T07:00:00Z"}
    assert second["links"][0]["sentiment"]["label"] == "positive"
    assert second["india_event"]["label"] == "results"
    assert [(row["entity_id"], row["available_at"]) for row in third["links"]] == [
        (identity("ent", 2), "2026-01-29T00:00:00Z")
    ]
    assert BODY not in response.text and EVIDENCE not in response.text


def test_the_last_run_is_the_feeds_bundle(rerun):
    client, _ = rerun
    last = client.get(RUNS.format(DOC)).json()["data"][-1]
    bundle = next(
        item
        for item in client.get(FEED_V2).json()["data"]
        if item["document"]["document_id"] == DOC
    )
    assert last["manifest"] == bundle["manifests"][-1]
    for field in ("analyses", "links", "india_event", "novelty"):
        assert last[field] == bundle[field]


def test_as_of_gives_what_was_known_then(rerun):
    client, _ = rerun

    def known(when):
        return client.get(RUNS.format(DOC), params={"as_of": when.isoformat()})

    assert known(at(9)).status_code == 404  # nothing was signed yet
    # The day 29 link is not there on day 25: it had not been made.
    assert [len(known(at(day)).json()["data"]) for day in (10, 19, 20, 25, 30)] == [1, 1, 2, 2, 3]
    assert known(at(25)).json()["as_of"] == "2026-01-25T00:00:00Z"
    assert client.get(RUNS.format(DOC), params={"as_of": "2026-01-25T00:00:00"}).status_code == 422


def test_pages_join_up_and_a_cursor_belongs_to_its_document(rerun):
    client, _ = rerun
    whole = client.get(RUNS.format(DOC)).json()["data"]
    pages, params = [], {"limit": 1}
    while True:
        page = client.get(RUNS.format(DOC), params=params).json()
        pages += page["data"]
        if not page["pagination"]["has_more"]:
            break
        params = {"limit": 1, "cursor": page["pagination"]["next_cursor"]}
    assert pages == whole and len(whole) == 3
    cursor = params["cursor"]
    for path, query in (
        (RUNS.format(identity("doc", 2)), {"cursor": cursor}),
        (RUNS.format(DOC), {"cursor": "broken"}),
        (RUNS.format(DOC), {"cursor": cursor, "as_of": at(25).isoformat()}),
        (RUNS.format(DOC), {"limit": 0}),
        (RUNS.format(DOC), {"limit": 101}),
    ):
        refused = client.get(path, params=query)
        assert refused.status_code == 422, (path, query)
        assert refused.json()["error"]["code"] == "INVALID_ARGUMENT"


def test_the_feeds_exclusions_hold(rerun):
    client, repository = rerun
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
    # Never signed, on hold, unknown.
    for number in (4, 6, 99):
        assert client.get(RUNS.format(identity("doc", number))).status_code == 404
    withdraw(repository.sessions, DOC, "publisher takedown")
    gone = client.get(RUNS.format(DOC)).json()
    assert gone["withdrawal"]["reason"] == "publisher takedown"
    assert len(gone["data"]) == 3
    for run in gone["data"]:
        assert (run["analyses"], run["links"]) == ([], [])
        assert run["india_event"] is None and run["novelty"] is None


def test_the_scope_is_the_feeds(corpus):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from aegis.security.service_token import mint_service_token

    _, repository = corpus
    key = Ed25519PrivateKey.generate()
    settings = Settings(
        _env_file=None,
        security_enabled=True,
        oidc_issuer="https://owner.test/aegis",
        oidc_audience="aegisnews",
        oidc_algorithms=["EdDSA"],
        otel_enabled=False,
    )
    app = create_app(settings)
    app.state.ingestion_service = SimpleNamespace(repository=repository)
    app.state.token_validator = TokenValidator(settings, public_keys={"sync": key.public_key()})

    def bearer(scope):
        token = mint_service_token(
            key,
            key_id="sync",
            issuer=settings.oidc_issuer,
            audience=settings.oidc_audience,
            client_id="stockviz-sync",
            scopes=[scope],
            lifetime=timedelta(minutes=5),
            maximum_lifetime=timedelta(seconds=settings.oidc_max_token_lifetime),
        )
        return {"Authorization": "Bearer " + token}

    with TestClient(app) as client:
        path = RUNS.format(DOC)
        assert client.get(path).status_code == 401
        assert client.get(path, headers=bearer("documents:read")).status_code == 403
        assert client.get(path, headers=bearer("feed:read")).status_code == 200


async def test_a_real_second_run_leaves_the_first_as_it_was(integrated):
    """Through the pipeline and its signer: what run 1 returned, it still returns."""
    service, pipeline, worker, _, _, _ = integrated
    doc, _, _ = await processed(integrated)
    app = create_app(Settings(_env_file=None, security_enabled=False, otel_enabled=False))
    app.state.ingestion_service = service
    client = TestClient(app)
    path = RUNS.format(doc.document_id)
    before = client.get(path).json()["data"]
    assert len(before) == 1

    run_key = uuid4().hex
    ids = []
    for task in ("entities", "topics", "resolution", "linking"):
        result = await worker.analyze(task, doc.document_id, run_key, "rerun")
        assert result["status"] == "completed", task
        ids.append(result["analysis_id"])
    await worker.provenance(doc.document_id, run_key, ids)

    after = client.get(path).json()["data"]
    assert len(after) == 2 and after[0] == before[0]
    assert set(analysis_ids(after[1])) == set(ids[1:])  # the extraction is never served
    (row,) = after[1]["links"]
    assert before[0]["links"] == []
    then = before[0]["manifest"]["signed_at"]
    assert datetime.fromisoformat(row["available_at"]) > datetime.fromisoformat(then)
    known = client.get(path, params={"as_of": then}).json()["data"]
    assert known == before
    assert (await pipeline.verify_document(doc.document_id, service.storage)).valid
