"""Validity dates of asset mappings (issue #14), on PostgreSQL."""
# ruff: noqa: F811 -- pytest imports the disposable-schema fixture by name.

import os
import subprocess
import sys
from datetime import UTC, date, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url

from aegis.entities.registry import InstrumentSeed, ListRefused, register
from aegis.entities.validity import document_day
from aegis.intelligence.pipeline import AnalysisPipeline
from aegis.intelligence.subjects import filing_subject
from aegis.persistence.models import AssetMappingRow, DocumentRow, EntityRow, SourceRow
from aegis.settings import Settings
from apps.api.main import create_app
from tests.ingestion.test_pipeline import repository  # noqa: F401
from tests.integration.test_feed import analysis, identity, seed_doc

pytestmark = [pytest.mark.integration, pytest.mark.database]
NOW = datetime(2026, 12, 25, 12, tzinfo=UTC)
FIRST, SECOND, THIRD = date(2026, 12, 11), date(2026, 12, 18), date(2026, 12, 25)
OLD_ISIN, NEW_ISIN = "INE000A01018", "INE000A01026"


def company(name, symbol, isin, *extra, code=None):
    listings = [{"identifier": symbol, "venue": "XNSE"}, {"scheme": "isin", "identifier": isin}]
    if code:
        listings.append({"identifier": code, "venue": "XBOM"})
    return InstrumentSeed.model_validate({"name": name, "listings": [*listings, *extra]})


ASHA = company("Asha Foods Limited", "ASHA", OLD_ISIN, code="500001")
BIRCH = company("Birch Trading Limited", "BIRCH", "INE111B01017", code="500002")


def periods(session, identifier):
    return session.execute(
        select(AssetMappingRow.valid_from, AssetMappingRow.valid_to)
        .where(AssetMappingRow.identifier == identifier)
        .order_by(AssetMappingRow.valid_to.asc().nulls_last())
    ).all()


def entity(session, name):
    return session.scalar(select(EntityRow.entity_id).where(EntityRow.canonical_name == name))


def test_a_complete_list_closes_what_it_dropped_and_deletes_nothing(repository):
    with repository.sessions.begin() as session:
        # Listings outside the Indian list, and unknown starts, are left as they are.
        other = InstrumentSeed.model_validate(
            {"name": "Atlas Labs", "listings": [{"identifier": "ATLS", "venue": "XNAS"}]}
        )
        register(session, [ASHA, BIRCH, other], NOW)
        assert periods(session, OLD_ISIN) == [(None, None)]
        # A partial file never closes anything.
        assert register(session, [ASHA], NOW).mappings_closed == ()
        report = register(session, [ASHA], NOW, SECOND)
        assert report.mappings_closed == (
            "exchange_symbol:500002@XBOM",
            "exchange_symbol:BIRCH@XNSE",
            "isin:INE111B01017",
        )
        assert periods(session, "INE111B01017") == [(None, SECOND)]
        assert periods(session, "ATLS") == periods(session, OLD_ISIN) == [(None, None)]
        assert session.scalar(select(func.count()).select_from(AssetMappingRow)) == 7
        assert entity(session, BIRCH.name)
        again = register(session, [ASHA], NOW, SECOND)
        assert again.mappings_closed == () and again.mappings_created == 0


def test_a_returning_listing_starts_a_new_period_for_the_same_company(repository):
    with repository.sessions.begin() as session:
        register(session, [ASHA, BIRCH], NOW, FIRST)
        register(session, [ASHA], NOW, SECOND)
        # A plain seed does not bring a closed listing back; it says so instead.
        plain = register(session, [BIRCH], NOW)
        assert plain.mappings_created == 0 and len(plain.listings_closed_here) == 3
        report = register(session, [ASHA, BIRCH], NOW, THIRD)
        assert report.entities_created == 0 and len(report.mappings_reopened) == 3
        # Out of the list from SECOND, back by THIRD: the gap is kept.
        assert periods(session, "BIRCH") == [(None, SECOND), (THIRD, None)]
        rows = session.scalars(
            select(AssetMappingRow).where(AssetMappingRow.identifier == "BIRCH")
        ).all()
        assert len({row.entity_id for row in rows}) == 1
        assert len({row.mapping_id for row in rows}) == 2
        again = register(session, [ASHA, BIRCH], NOW, THIRD)
        assert (again.mappings_created, again.mappings_reopened, again.mappings_dated) == (0, (), 0)


def test_a_period_that_began_again_keeps_its_own_start(repository):
    """The file still gives the symbol's first start, from before it left the list."""
    dated = InstrumentSeed.model_validate(
        {
            "name": BIRCH.name,
            "listings": [{"identifier": "BIRCH", "venue": "XNSE", "valid_from": "2015-01-01"}],
        }
    )
    with repository.sessions.begin() as session:
        register(session, [ASHA, dated], NOW, FIRST)
        register(session, [ASHA], NOW, SECOND)
        for _ in range(2):
            register(session, [ASHA, dated], NOW, THIRD)
            assert periods(session, "BIRCH") == [(date(2015, 1, 1), SECOND), (THIRD, None)]


def test_a_suspicious_or_older_list_is_refused(repository):
    with repository.sessions.begin() as session:
        register(session, [ASHA, BIRCH], NOW, FIRST)
        with pytest.raises(ListRefused, match="3 listings would be closed, more than 2"):
            register(session, [ASHA], NOW, SECOND, close_limit=2)
        register(session, [ASHA], NOW, SECOND)
        with pytest.raises(ListRefused, match="oldest first"):
            register(session, [ASHA, BIRCH], NOW, FIRST)


def test_the_exchanges_date_replaces_the_day_a_list_noticed(repository):
    renamed = company(
        ASHA.name,
        "ASHAFOODS",
        OLD_ISIN,
        {"identifier": "ASHA", "venue": "XNSE", "valid_to": "2026-12-15"},
        code="500001",
    )
    with repository.sessions.begin() as session:
        register(session, [ASHA], NOW, FIRST)
        register(session, [company(ASHA.name, "ASHAFOODS", OLD_ISIN, code="500001")], NOW, SECOND)
        assert periods(session, "ASHA") == [(None, SECOND)]
        report = register(session, [renamed], NOW, THIRD)
        assert report.mappings_dated == 1 and report.mappings_created == 0
        assert periods(session, "ASHA") == [(None, date(2026, 12, 15))]
    with repository.sessions.begin() as session:
        assert register(session, [renamed], NOW, THIRD).mappings_dated == 0


def test_a_symbol_passes_to_another_company_and_each_document_finds_its_own(repository):
    given_up = date(2010, 7, 26)
    banyan = company(
        "Banyan Ventures Limited",
        "BANYAN",
        "INE222C01016",
        {"identifier": "BTIL", "venue": "XNSE", "valid_to": given_up.isoformat()},
    )
    holder = company("Birch Tea Limited", "BTIL", "INE333D01015")
    with repository.sessions.begin() as session:
        # Stored first as Banyan's current symbol, by a list from before the change.
        register(session, [company(banyan.name, "BTIL", "INE222C01016")], NOW)
        report = register(session, [holder, banyan], NOW)
        assert report.listing_conflicts == ()
        assert periods(session, "BTIL") == [(None, given_up), (None, None)]
        filing = {"symbol": "BTIL"}
        subject = lambda day: filing_subject(session, filing, day).entity_id  # noqa: E731
        # Birch Tea's start is unknown. Before the recorded change the symbol was Banyan's.
        assert subject(date(2009, 1, 1)) == entity(session, banyan.name)
        assert subject(given_up) == entity(session, holder.name)
        assert filing_subject(session, filing).entity_id == entity(session, holder.name)


def test_the_documents_day_is_the_sources_but_never_after_aegis_saw_it():
    seen = datetime(2026, 12, 11, 20, 0, tzinfo=UTC)  # 01:30 on the 12th in India
    assert document_day(None, seen) == date(2026, 12, 12)
    assert document_day(datetime(2026, 5, 2, 11, 16, tzinfo=UTC), seen) == date(2026, 5, 2)
    assert document_day(datetime(2027, 1, 1, tzinfo=UTC), seen) == date(2026, 12, 12)


def test_links_and_feed_use_the_mappings_of_the_documents_day(repository):
    """A company whose ISIN changed on SECOND, and one document either side of it."""
    before, after = datetime(2026, 12, 14, tzinfo=UTC), datetime(2026, 12, 21, tzinfo=UTC)
    changed = company(ASHA.name, "ASHA", NEW_ISIN, code="500001")
    # The new ISIN is the same company's only by name: exchanges give no link between them.
    with repository.sessions.begin() as session:
        register(session, [ASHA], NOW, FIRST)
        report = register(session, [changed], NOW, SECOND)
        assert report.entities_created == 0
        assert periods(session, NEW_ISIN) == [(None, None)]  # its start is not known
        session.add(SourceRow(source_id=identity("src", 1), name="S", kind="feed", created_at=NOW))
        session.flush()
        for number, day in ((1, before), (2, after)):
            seed_doc(session, number, day, NOW, analyses=[number])
            session.get(DocumentRow, identity("doc", number)).title = "Asha Foods wins an order"
            analysis(
                session,
                number,
                number,
                "entity_resolution",
                NOW,
                [
                    {
                        "result_type": "entity_resolution",
                        "mention_id": identity("mention", number),
                        "entity_id": entity(session, ASHA.name),
                        "confidence": 1.0,
                    }
                ],
            )
    pipeline = AnalysisPipeline(repository, None, "local")  # type: ignore[arg-type]
    isins = [
        list(pipeline.linking_context(identity("doc", n), "run").isins.values()) for n in (1, 2)
    ]
    assert isins == [[OLD_ISIN], [NEW_ISIN]]

    app = create_app(Settings(_env_file=None, security_enabled=False, otel_enabled=False))
    app.state.ingestion_service = SimpleNamespace(repository=repository)
    client = TestClient(app)

    def feed(**params):
        response = client.get("/api/v1/feed/documents", params=params)
        assert response.status_code == 200, response.text
        return {
            item["document"]["document_id"]: {x["identifier"] for x in item["instruments"]}
            for item in response.json()["data"]
        }

    everything = feed()
    # Before SECOND the new ISIN cannot be ruled out, because its start is unknown.
    assert everything[identity("doc", 1)] == {"ASHA", "500001", OLD_ISIN, NEW_ISIN}
    assert everything[identity("doc", 2)] == {"ASHA", "500001", NEW_ISIN}
    assert set(feed(scheme="isin", identifier=OLD_ISIN)) == {identity("doc", 1)}
    assert set(feed(identifier="ASHA")) == set(everything)

    rows = client.get("/api/v1/assets/mappings", params={"scheme": "isin"}).json()["data"]
    assert {(r["identifier"], r["valid_from"], r["valid_to"]) for r in rows} == {
        (OLD_ISIN, None, SECOND.isoformat()),
        (NEW_ISIN, None, None),
    }
    valid = client.get(
        "/api/v1/assets/mappings", params={"scheme": "isin", "valid_on": THIRD.isoformat()}
    ).json()["data"]
    assert [r["identifier"] for r in valid] == [NEW_ISIN]


def test_the_migration_keeps_old_rows_and_loses_nothing_on_the_way_back():
    """On its own scratch database, as scripts/verify_migrations.py does."""
    url = os.environ.get("AEGIS_INGESTION_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set AEGIS_INGESTION_TEST_DATABASE_URL to a disposable PostgreSQL database")
    name = f"aegis_validity_test_{uuid4().hex}"
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    scratch = make_url(url).set(database=name).render_as_string(hide_password=False)
    engine = create_engine(scratch)

    def alembic(*args):
        environment = {**os.environ, "AEGIS_DATABASE_URL": scratch}
        subprocess.run([sys.executable, "-m", "alembic", *args], env=environment, check=True)

    def rows(columns):
        with engine.connect() as connection:
            return connection.execute(
                text(f"SELECT {columns} FROM asset_mappings ORDER BY mapping_id")
            ).all()

    def insert(number, identifier, dates=None):
        names = ", valid_from, valid_to" if dates else ""
        values = ", :start, :end" if dates else ""
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO asset_mappings (mapping_id, entity_id, scheme, identifier, venue,"
                    f" created_at{names}) VALUES (:id, :entity, 'exchange_symbol', :identifier,"
                    f" 'XNSE', :now{values})"
                ),
                {
                    "id": identity("map", number),
                    "entity": identity("ent", 1),
                    "identifier": identifier,
                    "now": NOW,
                    "start": dates and dates[0],
                    "end": dates and dates[1],
                },
            )

    try:
        alembic("upgrade", "feed_state_0001")
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO entities (entity_id, canonical_name, kind, created_at)"
                    " VALUES (:id, 'Asha Foods Limited', 'organization', :now)"
                ),
                {"id": identity("ent", 1), "now": NOW},
            )
        insert(1, "ASHA")
        before = rows("mapping_id, identifier, venue, created_at")
        alembic("upgrade", "head")
        assert rows("mapping_id, identifier, venue, created_at") == before
        assert rows("valid_from, valid_to") == [(None, None)]
        insert(2, "ASHA", (None, FIRST))
        insert(3, "OLD", (FIRST, SECOND))
        dated = rows("*")
        alembic("downgrade", "feed_state_0001")
        # The open row stays, and so does the only row of a closed listing.
        assert [row[0] for row in rows("identifier")] == ["ASHA", "OLD"]
        alembic("upgrade", "head")
        assert rows("*") == dated
        alembic("check")
    finally:
        engine.dispose()
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        admin.dispose()
