"""Database operations for GA4 acquisition rollups."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

import asyncpg

from local_pulse.admin_platform.analytics_platform.repositories.persistence_templates import (
    ReplaceRowsSpec,
    execute_replace_rows,
)

ACQUISITION_REPLACE_SPEC = ReplaceRowsSpec(
    delete_query="DELETE FROM ga_daily_acquisition WHERE day = $1",
    insert_query="""
        INSERT INTO ga_daily_acquisition (
            day,
            source,
            medium,
            campaign,
            sessions,
            active_users,
            new_users,
            engaged_sessions,
            avg_session_duration,
            updated_at
        )
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, now())
    """,
)

GEO_DEVICE_REPLACE_SPEC = ReplaceRowsSpec(
    delete_query="DELETE FROM ga_daily_geo_device WHERE day = $1",
    insert_query="""
        INSERT INTO ga_daily_geo_device (
            day,
            country,
            region,
            device_category,
            sessions,
            active_users,
            updated_at
        )
        VALUES ($1, $2, $3, $4, $5, $6, now())
    """,
)


def _map_acquisition_row(row: GaAcquisitionRow) -> tuple[object, ...]:
    return (
        row.day,
        row.source,
        row.medium,
        row.campaign,
        row.sessions,
        row.active_users,
        row.new_users,
        row.engaged_sessions,
        float(row.avg_session_duration),
    )


def _map_geo_device_row(row: GaGeoDeviceRow) -> tuple[object, ...]:
    return (
        row.day,
        row.country,
        row.region,
        row.device_category,
        row.sessions,
        row.active_users,
    )


@dataclass(frozen=True)
class GaAcquisitionRow:
    day: dt.date
    source: str
    medium: str
    campaign: str
    sessions: int
    active_users: int
    new_users: int
    engaged_sessions: int
    avg_session_duration: float


@dataclass(frozen=True)
class GaGeoDeviceRow:
    day: dt.date
    country: str
    region: str
    device_category: str
    sessions: int
    active_users: int


class GaRepository:
    """Persistence for GA4 rollups."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def replace_acquisition(self, day: dt.date, rows: list[GaAcquisitionRow]) -> int:
        return await execute_replace_rows(
            self._pool,
            spec=ACQUISITION_REPLACE_SPEC,
            delete_args=(day,),
            rows=rows,
            mapper=_map_acquisition_row,
        )

    async def replace_geo_device(self, day: dt.date, rows: list[GaGeoDeviceRow]) -> int:
        return await execute_replace_rows(
            self._pool,
            spec=GEO_DEVICE_REPLACE_SPEC,
            delete_args=(day,),
            rows=rows,
            mapper=_map_geo_device_row,
        )
