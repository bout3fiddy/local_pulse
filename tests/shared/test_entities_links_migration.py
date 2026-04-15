"""Regression test for the entities.links unification migration.

Postgres isn't available at this test layer, so the SQL merge semantics are
mirrored in Python and asserted as an oracle.
"""

from __future__ import annotations

from local_pulse.shared import schema_migrations

MIGRATION_FILENAME = "20260411120000_entities_unify_links.sql"


def _find_migration() -> schema_migrations.MigrationFile:
    for migration in schema_migrations.load_migration_files():
        if migration.filename == MIGRATION_FILENAME:
            return migration
    raise AssertionError(
        f"Migration {MIGRATION_FILENAME} not found in platform/database/postgres/migrations"
    )


def test_entities_unify_links_migration_is_picked_up_by_loader() -> None:
    migration = _find_migration()
    assert migration.filename == MIGRATION_FILENAME
    assert migration.path.exists()


def test_entities_unify_links_migration_contains_expected_ddl() -> None:
    migration = _find_migration()
    sql = " ".join(migration.sql.split())

    assert "ALTER TABLE entities ADD COLUMN IF NOT EXISTS links JSONB" in sql
    assert "UPDATE entities" in sql
    # Merge both legacy columns
    assert "jsonb_each_text(COALESCE(social_media" in sql
    assert "jsonb_array_elements(COALESCE(urls" in sql
    # Dedupe via UNION (set semantics)
    assert "UNION" in sql
    assert "ALTER TABLE entities DROP COLUMN IF EXISTS social_media" in sql
    assert "ALTER TABLE entities DROP COLUMN IF EXISTS urls" in sql


def test_entities_unify_links_migration_is_the_schema_head() -> None:
    """The new migration should be the most recent file — no later migrations
    were introduced in parallel."""
    assert schema_migrations.schema_head() == MIGRATION_FILENAME


# ---------------------------------------------------------------------------
# Pure-Python reference for the SQL merge semantics
# ---------------------------------------------------------------------------


def _merge_entity_links(
    social_media: dict[str, str] | None,
    urls: list[dict[str, str]] | None,
) -> list[dict[str, str]]:
    """Python mirror of the SQL backfill block in the migration.

    Keep this in sync with the migration file — if the SQL logic changes,
    this function must be updated so the tests stay honest.
    """
    merged: set[tuple[str, str]] = set()

    if social_media:
        for key, value in social_media.items():
            if isinstance(key, str) and isinstance(value, str) and key and value:
                merged.add((key, value))

    if urls:
        for entry in urls:
            if not isinstance(entry, dict):
                continue
            link_type = entry.get("type")
            link_url = entry.get("url")
            if (
                isinstance(link_type, str)
                and isinstance(link_url, str)
                and link_type
                and link_url
            ):
                merged.add((link_type, link_url))

    return [
        {"type": t, "url": u}
        for (t, u) in sorted(merged, key=lambda pair: (pair[0], pair[1]))
    ]


def test_merge_python_reference_empty_inputs() -> None:
    assert _merge_entity_links(None, None) == []
    assert _merge_entity_links({}, []) == []


def test_merge_python_reference_social_media_only() -> None:
    out = _merge_entity_links(
        {"instagram": "https://instagram.com/a", "website": "https://example.com"},
        [],
    )
    assert {(x["type"], x["url"]) for x in out} == {
        ("instagram", "https://instagram.com/a"),
        ("website", "https://example.com"),
    }


def test_merge_python_reference_urls_only() -> None:
    out = _merge_entity_links(
        None,
        [
            {"type": "instagram", "url": "https://instagram.com/a"},
            {"type": "press_kit", "url": "https://example.com/press.pdf"},
        ],
    )
    assert {(x["type"], x["url"]) for x in out} == {
        ("instagram", "https://instagram.com/a"),
        ("press_kit", "https://example.com/press.pdf"),
    }


def test_merge_python_reference_overlapping_entries_dedupe() -> None:
    """Same (type, url) in both columns collapses to one entry."""
    out = _merge_entity_links(
        {"instagram": "https://instagram.com/a"},
        [{"type": "instagram", "url": "https://instagram.com/a"}],
    )
    assert out == [{"type": "instagram", "url": "https://instagram.com/a"}]


def test_merge_python_reference_disjoint_types_both_preserved() -> None:
    out = _merge_entity_links(
        {"instagram": "https://instagram.com/a"},
        [{"type": "press_kit", "url": "https://example.com/press.pdf"}],
    )
    assert {(x["type"], x["url"]) for x in out} == {
        ("instagram", "https://instagram.com/a"),
        ("press_kit", "https://example.com/press.pdf"),
    }


def test_merge_python_reference_malformed_entries_filtered_out() -> None:
    out = _merge_entity_links(
        {"instagram": "", "ok": "https://example.com"},
        [
            {"type": "", "url": "https://example.com"},
            {"type": "bad", "url": ""},
            {"type": "good", "url": "https://example.com/good"},
        ],
    )
    assert {(x["type"], x["url"]) for x in out} == {
        ("ok", "https://example.com"),
        ("good", "https://example.com/good"),
    }
