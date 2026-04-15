import asyncio
import hashlib
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path

import asyncpg

logger = logging.getLogger(__name__)

MIGRATION_TABLE_NAME = "schema_migrations"
MIGRATION_TABLE_FQN = f"public.{MIGRATION_TABLE_NAME}"
_ADVISORY_LOCK_KEY = 6_468_196_066_741_523_721
_LOCK_POLL_INTERVAL_SECONDS = 0.25
_LOCK_TIMEOUT_SECONDS = 30.0
_MIGRATION_SEARCH_PATH = "public, extensions"


class SchemaMigrationError(RuntimeError):
    """Base error for startup schema migration and verification failures."""


class SchemaMigrationLockTimeoutError(SchemaMigrationError):
    """Raised when the migration advisory lock cannot be acquired in time."""


class SchemaVerificationError(SchemaMigrationError):
    """Raised when the database schema does not match the repo migration head."""


@dataclass(frozen=True)
class MigrationFile:
    filename: str
    path: Path
    checksum: str

    @property
    def sql(self) -> str:
        return self.path.read_text()


def _resolve_migrations_dir() -> Path:
    current = Path(__file__).resolve()
    for parent in current.parents:
        candidate = parent / "platform" / "database" / "postgres" / "migrations"
        if candidate.is_dir():
            return candidate
    raise SchemaMigrationError("Could not locate platform/database/postgres/migrations")


def load_migration_files() -> tuple[MigrationFile, ...]:
    migrations_dir = _resolve_migrations_dir()
    files = sorted(migrations_dir.glob("*.sql"))
    migrations = tuple(
        MigrationFile(
            filename=path.name,
            path=path,
            checksum=hashlib.sha256(path.read_bytes()).hexdigest(),
        )
        for path in files
    )
    if not migrations:
        raise SchemaMigrationError(f"No SQL migrations found in {migrations_dir}")
    return migrations


def schema_head() -> str:
    return load_migration_files()[-1].filename


def _has_executable_sql(sql: str) -> bool:
    for line in sql.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("--"):
            return True
    return False


def _match_dollar_quote_tag(sql: str, start: int) -> str | None:
    match = re.match(r"\$(?:[A-Za-z_][A-Za-z0-9_]*)?\$", sql[start:])
    if match is None:
        return None
    return match.group(0)


def _split_sql_statements(sql: str) -> tuple[str, ...]:
    statements: list[str] = []
    current: list[str] = []
    quote_char: str | None = None
    dollar_tag: str | None = None
    in_line_comment = False
    in_block_comment = False
    index = 0
    length = len(sql)

    while index < length:
        char = sql[index]
        next_char = sql[index + 1] if index + 1 < length else ""

        if in_line_comment:
            current.append(char)
            if char == "\n":
                in_line_comment = False
            index += 1
            continue

        if in_block_comment:
            current.append(char)
            if char == "*" and next_char == "/":
                current.append(next_char)
                index += 2
                in_block_comment = False
                continue
            index += 1
            continue

        if dollar_tag is not None:
            if sql.startswith(dollar_tag, index):
                current.append(dollar_tag)
                index += len(dollar_tag)
                dollar_tag = None
                continue
            current.append(char)
            index += 1
            continue

        if quote_char is not None:
            current.append(char)
            if char == quote_char:
                if next_char == quote_char:
                    current.append(next_char)
                    index += 2
                    continue
                quote_char = None
            index += 1
            continue

        if char == "-" and next_char == "-":
            current.extend((char, next_char))
            index += 2
            in_line_comment = True
            continue

        if char == "/" and next_char == "*":
            current.extend((char, next_char))
            index += 2
            in_block_comment = True
            continue

        if char in {"'", '"'}:
            current.append(char)
            quote_char = char
            index += 1
            continue

        if char == "$":
            matched_tag = _match_dollar_quote_tag(sql, index)
            if matched_tag is not None:
                current.append(matched_tag)
                index += len(matched_tag)
                dollar_tag = matched_tag
                continue

        if char == ";":
            statement = "".join(current).strip()
            if statement and _has_executable_sql(statement):
                statements.append(statement)
            current = []
            index += 1
            continue

        current.append(char)
        index += 1

    trailing_statement = "".join(current).strip()
    if trailing_statement and _has_executable_sql(trailing_statement):
        statements.append(trailing_statement)

    return tuple(statements)


async def _table_exists(conn: asyncpg.Connection, table_name: str) -> bool:
    return bool(await conn.fetchval("SELECT to_regclass($1)", table_name))


async def _ensure_migration_table(conn: asyncpg.Connection) -> None:
    await conn.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {MIGRATION_TABLE_FQN} (
            filename TEXT PRIMARY KEY,
            checksum TEXT NOT NULL,
            applied_by TEXT NOT NULL,
            applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """
    )


async def _acquire_advisory_lock(
    conn: asyncpg.Connection,
    *,
    timeout_seconds: float = _LOCK_TIMEOUT_SECONDS,
) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        acquired = await conn.fetchval("SELECT pg_try_advisory_lock($1)", _ADVISORY_LOCK_KEY)
        if acquired:
            return
        await asyncio.sleep(_LOCK_POLL_INTERVAL_SECONDS)
    raise SchemaMigrationLockTimeoutError(
        f"Timed out waiting for advisory lock for {MIGRATION_TABLE_FQN}."
    )


async def _release_advisory_lock(conn: asyncpg.Connection) -> None:
    await conn.fetchval("SELECT pg_advisory_unlock($1)", _ADVISORY_LOCK_KEY)


async def _fetch_applied_migrations(conn: asyncpg.Connection) -> dict[str, str]:
    rows = await conn.fetch(f"SELECT filename, checksum FROM {MIGRATION_TABLE_FQN}")
    return {str(row["filename"]): str(row["checksum"]) for row in rows}


async def _set_migration_search_path(conn: asyncpg.Connection) -> None:
    await conn.execute(f"SET search_path TO {_MIGRATION_SEARCH_PATH}")


async def run_startup_migrations(
    pool: asyncpg.Pool,
    *,
    applied_by: str,
    lock_timeout_seconds: float = _LOCK_TIMEOUT_SECONDS,
) -> tuple[str, ...]:
    migrations = load_migration_files()
    async with pool.acquire() as conn:
        await _acquire_advisory_lock(conn, timeout_seconds=lock_timeout_seconds)
        try:
            await _ensure_migration_table(conn)
            await _set_migration_search_path(conn)
            applied = await _fetch_applied_migrations(conn)
            applied_names = set(applied)
            ran: list[str] = []
            for migration in migrations:
                applied_checksum = applied.get(migration.filename)
                if applied_checksum is not None:
                    if applied_checksum != migration.checksum:
                        raise SchemaMigrationError(
                            f"Applied migration checksum mismatch for {migration.filename}."
                        )
                    continue

                logger.info("Applying startup migration %s", migration.filename)
                sql = migration.sql
                async with conn.transaction():
                    if _has_executable_sql(sql):
                        for statement in _split_sql_statements(sql):
                            await conn.execute(statement)
                    else:
                        logger.info(
                            "Recording no-op startup migration %s without SQL execution",
                            migration.filename,
                        )
                    await conn.execute(
                        f"""
                        INSERT INTO {MIGRATION_TABLE_FQN} (filename, checksum, applied_by)
                        VALUES ($1, $2, $3)
                        """,
                        migration.filename,
                        migration.checksum,
                        applied_by,
                    )
                ran.append(migration.filename)
                applied_names.add(migration.filename)

            logger.info(
                "Startup migrations complete (%d applied, head=%s)",
                len(ran),
                migrations[-1].filename,
            )
            return tuple(ran)
        finally:
            await _release_advisory_lock(conn)


async def verify_schema_current(pool: asyncpg.Pool, *, service_name: str) -> None:
    migrations = load_migration_files()
    expected = {migration.filename: migration.checksum for migration in migrations}
    async with pool.acquire() as conn:
        if not await _table_exists(conn, MIGRATION_TABLE_FQN):
            raise SchemaVerificationError(
                f"{service_name} cannot start because {MIGRATION_TABLE_FQN} is missing. "
                "Startup migrations did not complete; check the frontend boot logs."
            )

        applied = await _fetch_applied_migrations(conn)

    missing = [filename for filename in expected if filename not in applied]
    if missing:
        raise SchemaVerificationError(
            f"{service_name} cannot start because database migrations are pending. "
            f"Missing head migration: {missing[-1]}."
        )

    checksum_mismatch = [
        filename for filename, checksum in expected.items() if applied.get(filename) != checksum
    ]
    if checksum_mismatch:
        raise SchemaVerificationError(
            f"{service_name} cannot start because migration checksums do not match for "
            f"{checksum_mismatch[0]}."
        )

    applied_only = sorted(set(applied) - set(expected))
    if applied_only:
        raise SchemaVerificationError(
            f"{service_name} cannot start because the database is ahead of this branch. "
            f"Unknown applied migration: {applied_only[0]}."
        )
