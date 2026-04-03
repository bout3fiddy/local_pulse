"""Token generation and validation for CLI-authenticated write flows."""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

from asyncpg import Pool

from local_pulse.shared.text_utils import normalize_email

CLI_TOKEN_PREFIX = "lp_cli"
LEGACY_CLI_TOKEN_PREFIXES = ("lp_mcp",)
SUPPORTED_CLI_TOKEN_PREFIXES = (CLI_TOKEN_PREFIX, *LEGACY_CLI_TOKEN_PREFIXES)
BEARER_PARTS = 2


class CLITokenAuthError(Exception):
    """Raised when CLI token validation fails."""


@dataclass(slots=True, frozen=True)
class CliPrincipal:
    """Authenticated principal for CLI-owned write routes."""

    user_id: str
    user_email: str
    token_id: str
    scope: str


@dataclass(slots=True, frozen=True)
class ParsedBearerToken:
    """Parsed token credentials extracted from Authorization header."""

    token_id: UUID
    secret: str


@dataclass(slots=True, frozen=True)
class CliTokenRecord:
    """Normalized token record loaded from persistent storage."""

    id: UUID
    user_id: str
    token_hash: str
    scopes: tuple[str, ...]
    expires_at: datetime | None
    revoked_at: datetime | None


def hash_token_secret(secret: str) -> str:
    """Hash token secret for persistent storage."""

    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def build_plaintext_token(token_id: UUID, secret: str) -> str:
    """Build token string shown once to the user."""

    return f"{CLI_TOKEN_PREFIX}_{token_id}_{secret}"


def parse_plaintext_token(token: str) -> tuple[UUID, str]:
    """Parse token format into token id and secret."""

    suffix = _strip_supported_token_prefix(token)
    try:
        token_id_raw, secret = suffix.split("_", 1)
    except ValueError as exc:
        raise CLITokenAuthError("Invalid CLI token format") from exc

    if not secret.strip():
        raise CLITokenAuthError("Invalid CLI token format")

    try:
        token_id = UUID(token_id_raw)
    except ValueError as exc:
        raise CLITokenAuthError("Invalid CLI token format") from exc
    return token_id, secret


def is_cli_plaintext_token(token: str) -> bool:
    """Return whether a plaintext token uses a supported CLI token prefix."""

    stripped = token.strip()
    return any(stripped.startswith(f"{prefix}_") for prefix in SUPPORTED_CLI_TOKEN_PREFIXES)


def generate_token_secret() -> str:
    """Generate a random token secret."""

    return secrets.token_urlsafe(32)


def _extract_bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise CLITokenAuthError("Missing Authorization header")

    parts = authorization.strip().split(" ", 1)
    if len(parts) != BEARER_PARTS or parts[0].lower() != "bearer":
        raise CLITokenAuthError("Invalid Authorization header format")
    return parts[1].strip()


def _strip_supported_token_prefix(token: str) -> str:
    stripped = token.strip()
    for prefix in SUPPORTED_CLI_TOKEN_PREFIXES:
        prefix_with_separator = f"{prefix}_"
        if stripped.startswith(prefix_with_separator):
            return stripped[len(prefix_with_separator) :]
    raise CLITokenAuthError("Invalid CLI token format")


def _parse_bearer_credentials(authorization: str | None) -> ParsedBearerToken:
    raw_token = _extract_bearer_token(authorization)
    token_id, secret = parse_plaintext_token(raw_token)
    return ParsedBearerToken(token_id=token_id, secret=secret)


def _coerce_token_id(token_id: object) -> UUID:
    if isinstance(token_id, UUID):
        return token_id
    try:
        return UUID(str(token_id))
    except ValueError as exc:
        raise CLITokenAuthError("Invalid CLI token") from exc


def _coerce_user_id(user_id: object) -> UUID:
    try:
        return UUID(str(user_id))
    except ValueError as exc:
        raise CLITokenAuthError("Invalid CLI token") from exc


def _coerce_scopes(scopes: object) -> tuple[str, ...]:
    if not isinstance(scopes, list | tuple):
        return ()
    return tuple(str(scope) for scope in scopes)


def _build_token_record(row: object) -> CliTokenRecord:
    if not isinstance(row, dict):
        raise CLITokenAuthError("Invalid CLI token")
    user_id = _coerce_user_id(row.get("user_id"))
    return CliTokenRecord(
        id=_coerce_token_id(row.get("id")),
        user_id=str(user_id),
        token_hash=str(row.get("token_hash") or ""),
        scopes=_coerce_scopes(row.get("scopes")),
        expires_at=row.get("expires_at"),
        revoked_at=row.get("revoked_at"),
    )


async def _load_token_record(pool: Pool, token_id: UUID) -> CliTokenRecord:
    row = await pool.fetchrow(
        """
        SELECT id, user_id, token_hash, scopes, expires_at, revoked_at
        FROM mcp_api_tokens
        WHERE id = $1
        LIMIT 1
        """,
        token_id,
    )
    if not row:
        raise CLITokenAuthError("Invalid CLI token")
    return _build_token_record(dict(row))


def _validate_token_state(record: CliTokenRecord, now: datetime) -> None:
    if record.revoked_at is not None:
        raise CLITokenAuthError("CLI token has been revoked")
    if record.expires_at is None or record.expires_at <= now:
        raise CLITokenAuthError("CLI token has expired")


def _validate_token_secret(record: CliTokenRecord, secret: str) -> None:
    provided_hash = hash_token_secret(secret)
    if not hmac.compare_digest(record.token_hash, provided_hash):
        raise CLITokenAuthError("Invalid CLI token")


def _validate_required_scope(record: CliTokenRecord, required_scope: str) -> None:
    if required_scope not in record.scopes:
        raise CLITokenAuthError("CLI token missing required scope")


def _validate_token_access(
    *,
    record: CliTokenRecord,
    secret: str,
    required_scope: str,
) -> None:
    now = datetime.now(timezone.utc)
    _validate_token_state(record, now)
    _validate_token_secret(record, secret)
    _validate_required_scope(record, required_scope)


async def _touch_token_usage(pool: Pool, token_id: UUID) -> None:
    await pool.execute(
        """
        UPDATE mcp_api_tokens
        SET last_used_at = NOW()
        WHERE id = $1
        """,
        token_id,
    )


async def _resolve_user_email(pool: Pool, user_id: str) -> str:
    parsed_user_id = _coerce_user_id(user_id)
    email = await pool.fetchval(
        """
        SELECT email
        FROM (
            SELECT lower(trim(email)) AS email, 0 AS source_rank
            FROM user_profiles
            WHERE id = $1
              AND email IS NOT NULL
              AND btrim(email) <> ''

            UNION ALL

            SELECT lower(trim(email)) AS email, 1 AS source_rank
            FROM user_identity_map
            WHERE legacy_user_id = $1
              AND email IS NOT NULL
              AND btrim(email) <> ''
        ) AS candidate_emails
        ORDER BY source_rank
        LIMIT 1
        """,
        parsed_user_id,
    )
    if not email:
        raise CLITokenAuthError("Token user account no longer exists")
    normalized = normalize_email(str(email))
    if not normalized:
        raise CLITokenAuthError("Token user account no longer exists")
    return normalized


async def authenticate_cli_bearer_token(
    *,
    pool: Pool,
    authorization: str | None,
    required_scope: str,
) -> CliPrincipal:
    """Authenticate and authorize a CLI bearer token."""

    parsed = _parse_bearer_credentials(authorization)
    record = await _load_token_record(pool, parsed.token_id)
    _validate_token_access(
        record=record,
        secret=parsed.secret,
        required_scope=required_scope,
    )
    user_id = record.user_id
    user_email = await _resolve_user_email(pool, user_id)
    await _touch_token_usage(pool, record.id)
    return CliPrincipal(
        user_id=user_id,
        user_email=user_email,
        token_id=str(record.id),
        scope=required_scope,
    )
