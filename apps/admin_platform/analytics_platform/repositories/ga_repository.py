"""Database operations for GA4 acquisition rollups."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

import asyncpg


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
        delete_query = "DELETE FROM ga_daily_acquisition WHERE day = $1"
        insert_query = """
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
        """
        values = [
            (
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
            for row in rows
        ]
        async with self._pool.acquire() as conn, conn.transaction():
            await conn.execute(delete_query, day)
            if values:
                await conn.executemany(insert_query, values)
        return len(values)

    async def replace_geo_device(self, day: dt.date, rows: list[GaGeoDeviceRow]) -> int:
        delete_query = "DELETE FROM ga_daily_geo_device WHERE day = $1"
        insert_query = """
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
        """
        values = [
            (
                row.day,
                row.country,
                row.region,
                row.device_category,
                row.sessions,
                row.active_users,
            )
            for row in rows
        ]
        async with self._pool.acquire() as conn, conn.transaction():
            await conn.execute(delete_query, day)
            if values:
                await conn.executemany(insert_query, values)
        return len(values)
