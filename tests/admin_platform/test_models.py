from __future__ import annotations

from apps.admin_platform.models import DatabaseTableStat


def test_database_table_stat_serializes_schema_alias() -> None:
    model = DatabaseTableStat(schema_name="public", table="events")

    payload = model.model_dump()

    assert payload["schema"] == "public"
    assert "schema_name" not in payload
