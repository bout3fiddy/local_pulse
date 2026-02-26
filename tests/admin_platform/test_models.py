from __future__ import annotations

from local_pulse.admin_platform.models import AdminBaseModel, DailyEngagementPoint, DatabaseTableStat


def test_database_table_stat_serializes_schema_alias() -> None:
    model = DatabaseTableStat(schema_name="public", table="events")

    payload = model.model_dump()

    assert payload["schema"] == "public"
    assert "schema_name" not in payload


def test_admin_models_use_shared_base_config() -> None:
    assert issubclass(DailyEngagementPoint, AdminBaseModel)

    model = DailyEngagementPoint(day="2026-02-24", unknown_field="ignored")
    payload = model.model_dump()

    assert payload["day"] == "2026-02-24"
    assert "unknown_field" not in payload
