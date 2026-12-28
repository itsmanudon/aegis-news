"""Asset mappings gain validity dates, so a closed or reused listing keeps its history.

The earlier schema holds one undated row per listing. ``downgrade`` therefore sets the dated
rows aside in ``asset_mappings_dated``, and a later ``upgrade`` puts them back, so going back
and forth loses nothing.
"""

import sqlalchemy as sa
from alembic import op

revision = "mapping_validity_0001"
down_revision = "feed_state_0001"
branch_labels = None
depends_on = None

ASIDE = "asset_mappings_dated"
COLUMNS = (
    "mapping_id, entity_id, scheme, identifier, venue, created_at, schema_version, "
    "valid_from, valid_to"
)


def upgrade() -> None:
    # Null on every existing row: when those listings began was never recorded.
    op.add_column("asset_mappings", sa.Column("valid_from", sa.Date()))
    op.add_column("asset_mappings", sa.Column("valid_to", sa.Date()))
    op.create_check_constraint("asset_mapping_validity", "asset_mappings", "valid_from < valid_to")
    # At most one open mapping per listing, as before. Closed ones may repeat it: a symbol
    # can pass to another company, and a listing can return.
    op.create_index(
        "asset_mapping_listing_period",
        "asset_mappings",
        ["scheme", "identifier", "venue", "valid_to"],
        unique=True,
        postgresql_nulls_not_distinct=True,
    )
    op.drop_index(
        "asset_mapping_listing", table_name="asset_mappings", postgresql_nulls_not_distinct=True
    )
    if sa.inspect(op.get_bind()).has_table(ASIDE):
        op.execute(
            f"INSERT INTO asset_mappings ({COLUMNS}) SELECT {COLUMNS} FROM {ASIDE} "
            "ON CONFLICT (mapping_id) DO UPDATE "
            "SET valid_from = excluded.valid_from, valid_to = excluded.valid_to"
        )
        op.drop_table(ASIDE)


def downgrade() -> None:
    dated = "FROM asset_mappings WHERE valid_from IS NOT NULL OR valid_to IS NOT NULL"
    if op.get_bind().scalar(sa.text(f"SELECT count(*) {dated}")):
        op.execute(f"CREATE TABLE {ASIDE} AS SELECT {COLUMNS} {dated}")
        # One row per listing can stay: the open one, else the one that ended last. The
        # others are closed, so they are in the table above.
        op.execute(
            """
            DELETE FROM asset_mappings a USING asset_mappings b
            WHERE a.scheme = b.scheme AND a.identifier = b.identifier
              AND a.venue IS NOT DISTINCT FROM b.venue
              AND a.valid_to IS NOT NULL
              AND (b.valid_to IS NULL OR b.valid_to > a.valid_to)
            """
        )
    op.create_index(
        "asset_mapping_listing",
        "asset_mappings",
        ["scheme", "identifier", "venue"],
        unique=True,
        postgresql_nulls_not_distinct=True,
    )
    op.drop_index(
        "asset_mapping_listing_period",
        table_name="asset_mappings",
        postgresql_nulls_not_distinct=True,
    )
    op.drop_constraint("asset_mapping_validity", "asset_mappings", type_="check")
    op.drop_column("asset_mappings", "valid_to")
    op.drop_column("asset_mappings", "valid_from")
