from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, call

import pytest

from local_pulse.shared import schema_migrations
from local_pulse.shared.schema_migrations import MigrationFile


def _build_migration(tmp_path: Path, filename: str, sql: str) -> MigrationFile:
    path = tmp_path / filename
    path.write_text(sql)
    return MigrationFile(
        filename=filename,
        path=path,
        checksum=schema_migrations.hashlib.sha256(path.read_bytes()).hexdigest(),
    )


class _AcquireContext:
    def __init__(self, conn: MagicMock) -> None:
        self._conn = conn

    async def __aenter__(self) -> MagicMock:
        return self._conn

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        return False


class _TransactionContext:
    async def __aenter__(self) -> None:
        return None

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        return False


def _build_pool(conn: MagicMock) -> MagicMock:
    pool = MagicMock()
    pool.acquire.return_value = _AcquireContext(conn)
    return pool


@pytest.mark.asyncio
async def test_run_startup_migrations_applies_missing_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = _build_migration(tmp_path, "0001.sql", "SELECT 1;")
    second = _build_migration(tmp_path, "0002.sql", "SELECT 2;")
    monkeypatch.setattr(schema_migrations, "load_migration_files", lambda: (first, second))

    conn = MagicMock()
    conn.fetchval = AsyncMock(side_effect=[True, True])
    conn.fetch = AsyncMock(return_value=[{"filename": first.filename, "checksum": first.checksum}])
    conn.execute = AsyncMock()
    conn.transaction.return_value = _TransactionContext()
    pool = _build_pool(conn)

    applied = await schema_migrations.run_startup_migrations(pool, applied_by="queue-worker")

    assert applied == (second.filename,)
    execute_calls = conn.execute.await_args_list
    assert any("CREATE TABLE IF NOT EXISTS public.schema_migrations" in args.args[0] for args in execute_calls)
    assert any(args.args[0] == "SET search_path TO public, extensions" for args in execute_calls)
    assert any(args.args[0] == "SELECT 2" for args in execute_calls)
    assert any(
        "INSERT INTO public.schema_migrations" in args.args[0]
        and args.args[1:] == (second.filename, second.checksum, "queue-worker")
        for args in execute_calls
    )


@pytest.mark.asyncio
async def test_run_startup_migrations_records_comment_only_files_without_execution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    noop = _build_migration(tmp_path, "0001.sql", "-- no-op placeholder\n")
    monkeypatch.setattr(schema_migrations, "load_migration_files", lambda: (noop,))

    conn = MagicMock()
    conn.fetchval = AsyncMock(side_effect=[True, True])
    conn.fetch = AsyncMock(return_value=[])
    conn.execute = AsyncMock()
    conn.transaction.return_value = _TransactionContext()
    pool = _build_pool(conn)

    applied = await schema_migrations.run_startup_migrations(pool, applied_by="queue-worker")

    assert applied == (noop.filename,)
    execute_calls = conn.execute.await_args_list
    assert any(args.args[0] == "SET search_path TO public, extensions" for args in execute_calls)
    assert not any(args.args[0] == noop.sql for args in execute_calls)
    assert any(
        "INSERT INTO public.schema_migrations" in args.args[0]
        and args.args[1:] == (noop.filename, noop.checksum, "queue-worker")
        for args in execute_calls
    )


@pytest.mark.asyncio
async def test_run_startup_migrations_executes_multi_statement_files_in_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sql = """
    CREATE EXTENSION IF NOT EXISTS "unaccent";
    CREATE OR REPLACE FUNCTION public.immutable_unaccent(input text)
    RETURNS text
    LANGUAGE sql
    IMMUTABLE
    PARALLEL SAFE
    AS $$
        SELECT unaccent(input);
    $$;
    ALTER TABLE posters ADD COLUMN IF NOT EXISTS search_tsv_simple tsvector;
    """
    migration = _build_migration(tmp_path, "0001.sql", sql)
    monkeypatch.setattr(schema_migrations, "load_migration_files", lambda: (migration,))

    conn = MagicMock()
    conn.fetchval = AsyncMock(side_effect=[True, True])
    conn.fetch = AsyncMock(return_value=[])
    conn.execute = AsyncMock()
    conn.transaction.return_value = _TransactionContext()
    pool = _build_pool(conn)

    await schema_migrations.run_startup_migrations(pool, applied_by="queue-worker")

    execute_calls = [args.args[0] for args in conn.execute.await_args_list]
    search_path_index = execute_calls.index("SET search_path TO public, extensions")
    first_statement_index = execute_calls.index('CREATE EXTENSION IF NOT EXISTS "unaccent"')
    assert search_path_index < first_statement_index
    assert "CREATE OR REPLACE FUNCTION public.immutable_unaccent" in execute_calls[first_statement_index + 1]
    assert "SELECT unaccent(input);" in execute_calls[first_statement_index + 1]
    assert execute_calls[first_statement_index + 2] == (
        "ALTER TABLE posters ADD COLUMN IF NOT EXISTS search_tsv_simple tsvector"
    )


@pytest.mark.asyncio
async def test_verify_schema_current_raises_when_ledger_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    migration = _build_migration(tmp_path, "0001.sql", "SELECT 1;")
    monkeypatch.setattr(schema_migrations, "load_migration_files", lambda: (migration,))

    conn = MagicMock()
    conn.fetchval = AsyncMock(return_value=None)
    conn.fetch = AsyncMock(return_value=[])
    pool = _build_pool(conn)

    with pytest.raises(schema_migrations.SchemaVerificationError, match="schema_migrations is missing"):
        await schema_migrations.verify_schema_current(pool, service_name="frontend")


@pytest.mark.asyncio
async def test_verify_schema_current_raises_when_database_is_behind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = _build_migration(tmp_path, "0001.sql", "SELECT 1;")
    second = _build_migration(tmp_path, "0002.sql", "SELECT 2;")
    monkeypatch.setattr(schema_migrations, "load_migration_files", lambda: (first, second))

    conn = MagicMock()
    conn.fetchval = AsyncMock(return_value="public.schema_migrations")
    conn.fetch = AsyncMock(return_value=[{"filename": first.filename, "checksum": first.checksum}])
    pool = _build_pool(conn)

    with pytest.raises(schema_migrations.SchemaVerificationError, match="database migrations are pending"):
        await schema_migrations.verify_schema_current(pool, service_name="frontend")


@pytest.mark.asyncio
async def test_verify_schema_current_raises_when_database_is_ahead(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    migration = _build_migration(tmp_path, "0001.sql", "SELECT 1;")
    monkeypatch.setattr(schema_migrations, "load_migration_files", lambda: (migration,))

    conn = MagicMock()
    conn.fetchval = AsyncMock(return_value="public.schema_migrations")
    conn.fetch = AsyncMock(
        return_value=[
            {"filename": migration.filename, "checksum": migration.checksum},
            {"filename": "9999.sql", "checksum": "extra"},
        ]
    )
    pool = _build_pool(conn)

    with pytest.raises(schema_migrations.SchemaVerificationError, match="database is ahead of this branch"):
        await schema_migrations.verify_schema_current(pool, service_name="frontend")
