"""Tests for WorkOS JWT verification module."""

import time
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from joserfc.errors import BadSignatureError, ExpiredTokenError, MissingClaimError

from local_pulse.shared.workos_auth import (
    JWKS_CACHE_TTL_SECONDS,
    WORKOS_AUTHKIT_TOKEN_AUDIENCE,
    WORKOS_ISSUER,
    WorkOSAuthInfrastructureError,
    WorkOSTokenValidationError,
    _fetch_jwks,
    clear_jwks_cache,
    get_identity_map_entry,
    is_workos_token_validation_error,
    resolve_internal_user_id,
    verify_workos_token,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

SAMPLE_WORKOS_USER_ID = "user_01HPGCS3Q2ZFAKE"
SAMPLE_EMAIL = "alice@example.com"
SAMPLE_SESSION_ID = "session_01HPGCS3Q2ZFAKE"

VALID_CLAIMS = {
    "iss": WORKOS_ISSUER,
    "aud": "client_test123",
    "sub": SAMPLE_WORKOS_USER_ID,
    "email": SAMPLE_EMAIL,
    "sid": SAMPLE_SESSION_ID,
    "org_id": "org_01",
    "role": "member",
    "permissions": ["read"],
    "exp": int(time.time()) + 3600,
    "iat": int(time.time()),
}


@pytest.fixture(autouse=True)
def _clear_cache():
    """Clear JWKS cache before and after each test."""
    clear_jwks_cache()
    yield
    clear_jwks_cache()


# ---------------------------------------------------------------------------
# verify_workos_token tests
# ---------------------------------------------------------------------------


def _mock_jwt_decode(claims_dict):
    """Create a mock jwt.decode return value with a claims object."""
    mock_token = MagicMock()
    mock_token.claims = claims_dict
    mock_token.validate = MagicMock()
    return mock_token


@pytest.mark.asyncio
async def test_verify_workos_token_success() -> None:
    """Successful JWT verification returns expected user dict shape."""
    mock_keyset = MagicMock()
    mock_response = MagicMock()
    mock_response.json.return_value = {"keys": []}
    mock_response.raise_for_status = MagicMock()

    with (
        patch("local_pulse.shared.workos_auth._fetch_jwks", return_value=mock_keyset),
        patch("local_pulse.shared.workos_auth.jwt.decode", return_value=_mock_jwt_decode(VALID_CLAIMS)),
        patch("local_pulse.shared.workos_auth.settings.workos_client_id", "client_test123"),
    ):
        result = await verify_workos_token("fake.jwt.token")

    assert result["id"] == SAMPLE_WORKOS_USER_ID
    assert result["workos_user_id"] == SAMPLE_WORKOS_USER_ID
    assert result["email"] == SAMPLE_EMAIL
    assert result["user_metadata"]["workos_session_id"] == SAMPLE_SESSION_ID
    assert result["user_metadata"]["org_id"] == "org_01"
    assert result["user_metadata"]["role"] == "member"
    assert result["user_metadata"]["permissions"] == ["read"]


@pytest.mark.asyncio
async def test_verify_workos_token_success_without_audience_claim() -> None:
    """AuthKit tokens without aud still verify successfully."""
    mock_keyset = MagicMock()
    claims_without_aud = {k: v for k, v in VALID_CLAIMS.items() if k != "aud"}

    with (
        patch("local_pulse.shared.workos_auth._fetch_jwks", return_value=mock_keyset),
        patch(
            "local_pulse.shared.workos_auth.jwt.decode",
            return_value=_mock_jwt_decode(claims_without_aud),
        ),
    ):
        result = await verify_workos_token("fake.jwt.token")

    assert result["id"] == SAMPLE_WORKOS_USER_ID
    assert result["email"] == SAMPLE_EMAIL


@pytest.mark.asyncio
async def test_verify_workos_token_accepts_configured_authkit_issuer() -> None:
    """Hosted AuthKit domains can be accepted via WORKOS_TOKEN_ISSUER."""
    mock_keyset = MagicMock()
    hosted_claims = {**VALID_CLAIMS, "iss": "https://universal-lotus-36.authkit.app"}

    with (
        patch("local_pulse.shared.workos_auth._fetch_jwks", return_value=mock_keyset),
        patch("local_pulse.shared.workos_auth.jwt.decode", return_value=_mock_jwt_decode(hosted_claims)),
        patch("local_pulse.shared.workos_auth.settings.workos_client_id", "client_test123"),
        patch("local_pulse.shared.workos_auth.settings.workos_token_issuer", "https://universal-lotus-36.authkit.app"),
    ):
        result = await verify_workos_token("fake.jwt.token")

    assert result["id"] == SAMPLE_WORKOS_USER_ID
    assert result["email"] == SAMPLE_EMAIL


@pytest.mark.asyncio
async def test_verify_workos_token_accepts_configured_issuer_audience_with_trailing_slash() -> None:
    """Audience validation should normalize configured issuer URLs like issuer validation does."""
    mock_keyset = MagicMock()
    hosted_claims = {
        **VALID_CLAIMS,
        "iss": "https://universal-lotus-36.authkit.app/",
        "aud": "https://universal-lotus-36.authkit.app/",
    }

    with (
        patch("local_pulse.shared.workos_auth._fetch_jwks", return_value=mock_keyset),
        patch("local_pulse.shared.workos_auth.jwt.decode", return_value=_mock_jwt_decode(hosted_claims)),
        patch("local_pulse.shared.workos_auth.settings.workos_client_id", "client_test123"),
        patch(
            "local_pulse.shared.workos_auth.settings.workos_token_issuer",
            "https://universal-lotus-36.authkit.app",
        ),
    ):
        result = await verify_workos_token("fake.jwt.token")

    assert result["id"] == SAMPLE_WORKOS_USER_ID
    assert result["email"] == SAMPLE_EMAIL


@pytest.mark.asyncio
async def test_verify_workos_token_accepts_authkit_api_claims() -> None:
    """Hosted AuthKit access tokens use the x/authkit issuer and audience."""
    mock_keyset = MagicMock()
    hosted_claims = {
        "iss": WORKOS_AUTHKIT_TOKEN_AUDIENCE,
        "aud": WORKOS_AUTHKIT_TOKEN_AUDIENCE,
        "sub": SAMPLE_WORKOS_USER_ID,
        "sid": SAMPLE_SESSION_ID,
        "exp": int(time.time()) + 3600,
        "iat": int(time.time()),
    }

    with (
        patch("local_pulse.shared.workos_auth._fetch_jwks", return_value=mock_keyset),
        patch("local_pulse.shared.workos_auth.jwt.decode", return_value=_mock_jwt_decode(hosted_claims)),
    ):
        result = await verify_workos_token("fake.jwt.token")

    assert result["id"] == SAMPLE_WORKOS_USER_ID
    assert result["email"] == ""


@pytest.mark.asyncio
async def test_verify_workos_token_accepts_user_management_client_issuer() -> None:
    """Sealed-session access tokens currently use the user_management/client issuer."""
    mock_keyset = MagicMock()
    hosted_claims = {
        "iss": "https://api.workos.com/user_management/client_test123",
        "sub": SAMPLE_WORKOS_USER_ID,
        "sid": SAMPLE_SESSION_ID,
        "exp": int(time.time()) + 3600,
        "iat": int(time.time()),
    }

    with (
        patch("local_pulse.shared.workos_auth._fetch_jwks", return_value=mock_keyset),
        patch("local_pulse.shared.workos_auth.jwt.decode", return_value=_mock_jwt_decode(hosted_claims)),
        patch("local_pulse.shared.workos_auth.settings.workos_client_id", "client_test123"),
    ):
        result = await verify_workos_token("fake.jwt.token")

    assert result["id"] == SAMPLE_WORKOS_USER_ID
    assert result["email"] == ""


@pytest.mark.asyncio
async def test_verify_workos_token_accepts_user_management_audience_with_trailing_slash() -> None:
    """Audience validation should accept user_management URLs with or without a trailing slash."""
    mock_keyset = MagicMock()
    hosted_claims = {
        "iss": "https://api.workos.com/user_management/client_test123/",
        "aud": "https://api.workos.com/user_management/client_test123/",
        "sub": SAMPLE_WORKOS_USER_ID,
        "sid": SAMPLE_SESSION_ID,
        "exp": int(time.time()) + 3600,
        "iat": int(time.time()),
    }

    with (
        patch("local_pulse.shared.workos_auth._fetch_jwks", return_value=mock_keyset),
        patch("local_pulse.shared.workos_auth.jwt.decode", return_value=_mock_jwt_decode(hosted_claims)),
        patch("local_pulse.shared.workos_auth.settings.workos_client_id", "client_test123"),
    ):
        result = await verify_workos_token("fake.jwt.token")

    assert result["id"] == SAMPLE_WORKOS_USER_ID
    assert result["email"] == ""


@pytest.mark.asyncio
async def test_verify_workos_token_invalid_issuer() -> None:
    """Token with wrong issuer is rejected."""
    bad_claims = {**VALID_CLAIMS, "iss": "https://evil.example.com/"}
    mock_keyset = MagicMock()

    with (
        patch("local_pulse.shared.workos_auth._fetch_jwks", return_value=mock_keyset),
        patch("local_pulse.shared.workos_auth.jwt.decode", return_value=_mock_jwt_decode(bad_claims)),
        patch("local_pulse.shared.workos_auth.settings.workos_client_id", "client_test123"),
        patch("local_pulse.shared.workos_auth.settings.workos_token_issuer", None),
        pytest.raises(Exception, match="iss"),
    ):
        await verify_workos_token("fake.jwt.token")


@pytest.mark.asyncio
async def test_verify_workos_token_missing_sub() -> None:
    """Token without sub claim is rejected."""
    no_sub = {k: v for k, v in VALID_CLAIMS.items() if k != "sub"}
    mock_keyset = MagicMock()

    with (
        patch("local_pulse.shared.workos_auth._fetch_jwks", return_value=mock_keyset),
        patch("local_pulse.shared.workos_auth.jwt.decode", return_value=_mock_jwt_decode(no_sub)),
        patch("local_pulse.shared.workos_auth.settings.workos_client_id", "client_test123"),
        pytest.raises(Exception, match="sub"),
    ):
        await verify_workos_token("fake.jwt.token")


def test_is_workos_token_validation_error_is_narrow() -> None:
    """Generic ValueError instances should not be treated as JWT validation failures."""
    assert is_workos_token_validation_error(WorkOSTokenValidationError("Invalid iss claim"))
    assert not is_workos_token_validation_error(ValueError("db unavailable"))


@pytest.mark.asyncio
async def test_verify_workos_token_missing_exp() -> None:
    """Token without exp claim is rejected."""
    no_exp = {k: v for k, v in VALID_CLAIMS.items() if k != "exp"}
    mock_keyset = MagicMock()

    with (
        patch("local_pulse.shared.workos_auth._fetch_jwks", return_value=mock_keyset),
        patch("local_pulse.shared.workos_auth.jwt.decode", return_value=_mock_jwt_decode(no_exp)),
        patch("local_pulse.shared.workos_auth.settings.workos_client_id", "client_test123"),
        pytest.raises(MissingClaimError, match="exp"),
    ):
        await verify_workos_token("fake.jwt.token")


@pytest.mark.asyncio
async def test_verify_workos_token_expired_token() -> None:
    """Expired token is rejected."""
    expired_claims = {**VALID_CLAIMS, "exp": int(time.time()) - 3600}
    mock_keyset = MagicMock()

    with (
        patch("local_pulse.shared.workos_auth._fetch_jwks", return_value=mock_keyset),
        patch("local_pulse.shared.workos_auth.jwt.decode", return_value=_mock_jwt_decode(expired_claims)),
        patch("local_pulse.shared.workos_auth.settings.workos_client_id", "client_test123"),
        pytest.raises(ExpiredTokenError, match="exp"),
    ):
        await verify_workos_token("fake.jwt.token")


@pytest.mark.asyncio
async def test_verify_workos_token_cache_invalidation_on_signature_failure() -> None:
    """JWKS cache is invalidated and retried once on verification failure."""
    import local_pulse.shared.workos_auth as mod

    mock_keyset = MagicMock()
    # Simulate cache being populated
    mod._jwks_cache = mock_keyset
    mod._jwks_cache_time = time.monotonic()

    call_count = 0

    async def mock_fetch():
        return mock_keyset

    def mock_decode_fail(token, key_set):
        nonlocal call_count
        call_count += 1
        raise BadSignatureError("signature verification failed")

    with (
        patch("local_pulse.shared.workos_auth._fetch_jwks", side_effect=mock_fetch),
        patch("local_pulse.shared.workos_auth.jwt.decode", side_effect=mock_decode_fail),
        patch("local_pulse.shared.workos_auth.settings.workos_client_id", "client_test123"),
        pytest.raises(BadSignatureError, match="signature verification failed"),
    ):
        await verify_workos_token("fake.jwt.token")

    # Should have been called twice (initial + retry)
    assert call_count == 2


@pytest.mark.asyncio
async def test_verify_workos_token_invalid_audience_does_not_retry() -> None:
    mock_keyset = MagicMock()
    bad_audience_claims = {**VALID_CLAIMS, "aud": "client_other"}

    with (
        patch("local_pulse.shared.workos_auth._fetch_jwks", return_value=mock_keyset),
        patch("local_pulse.shared.workos_auth.jwt.decode", return_value=_mock_jwt_decode(bad_audience_claims)) as mock_decode,
        patch("local_pulse.shared.workos_auth.settings.workos_client_id", "client_test123"),
        pytest.raises(Exception, match="aud"),
    ):
        await verify_workos_token("fake.jwt.token")

    mock_decode.assert_called_once()


# ---------------------------------------------------------------------------
# _fetch_jwks cache tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_fetch_jwks_caches_response() -> None:
    """JWKS is cached and not re-fetched within TTL."""
    mock_response = MagicMock()
    mock_response.json.return_value = {
        "keys": [
            {
                "kty": "RSA",
                "kid": "test-kid",
                "n": "fake_n_value",
                "e": "AQAB",
                "use": "sig",
                "alg": "RS256",
            }
        ]
    }
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.get.return_value = mock_response
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)

    with (
        patch("local_pulse.shared.workos_auth.settings") as mock_settings,
        patch("local_pulse.shared.workos_auth.async_http_client", return_value=mock_client),
        patch("local_pulse.shared.workos_auth.KeySet.import_key_set") as mock_import,
    ):
        mock_settings.workos_client_id = "client_test123"
        mock_keyset = MagicMock()
        mock_import.return_value = mock_keyset

        result1 = await _fetch_jwks()
        result2 = await _fetch_jwks()

    # Should only fetch once (second call uses cache)
    assert mock_client.get.call_count == 1
    assert result1 is result2


@pytest.mark.asyncio
async def test_fetch_jwks_refetches_after_ttl() -> None:
    """JWKS is re-fetched after TTL expires."""
    import local_pulse.shared.workos_auth as mod

    mock_keyset = MagicMock()
    # Simulate expired cache
    mod._jwks_cache = mock_keyset
    mod._jwks_cache_time = time.monotonic() - JWKS_CACHE_TTL_SECONDS - 1

    mock_response = MagicMock()
    mock_response.json.return_value = {"keys": [{"kty": "RSA", "kid": "new", "n": "n", "e": "AQAB", "use": "sig", "alg": "RS256"}]}
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.get.return_value = mock_response
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)

    with (
        patch("local_pulse.shared.workos_auth.settings") as mock_settings,
        patch("local_pulse.shared.workos_auth.async_http_client", return_value=mock_client),
        patch("local_pulse.shared.workos_auth.KeySet.import_key_set") as mock_import,
    ):
        mock_settings.workos_client_id = "client_test123"
        new_keyset = MagicMock()
        mock_import.return_value = new_keyset

        result = await _fetch_jwks()

    assert mock_client.get.call_count == 1
    assert result is new_keyset


@pytest.mark.asyncio
async def test_fetch_jwks_wraps_http_failures() -> None:
    """JWKS transport failures should surface as auth infrastructure errors."""
    request = httpx.Request("GET", "https://api.workos.com/sso/jwks/client_test123")

    class _BrokenClient:
        async def get(self, _url: str) -> None:
            raise httpx.ConnectError("boom", request=request)

    @asynccontextmanager
    async def _broken_http_client(**_kwargs):
        yield _BrokenClient()

    with (
        patch("local_pulse.shared.workos_auth.settings.workos_client_id", "client_test123"),
        patch("local_pulse.shared.workos_auth.async_http_client", _broken_http_client),
        pytest.raises(WorkOSAuthInfrastructureError, match="Failed to fetch WorkOS JWKS"),
    ):
        await _fetch_jwks()


# ---------------------------------------------------------------------------
# resolve_internal_user_id tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_resolve_internal_user_id_existing_mapping() -> None:
    """Returns legacy_user_id when mapping exists."""
    pool = AsyncMock()
    legacy_uuid = "550e8400-e29b-41d4-a716-446655440000"
    pool.fetchrow.return_value = {"legacy_user_id": legacy_uuid}

    result = await resolve_internal_user_id(pool, "user_workos_123", "alice@example.com")

    assert result == legacy_uuid
    pool.fetchrow.assert_called_once()


@pytest.mark.asyncio
async def test_resolve_internal_user_id_new_user_with_legacy_profile() -> None:
    """Creates mapping linking to existing profile by email."""
    pool = AsyncMock()
    legacy_uuid = "550e8400-e29b-41d4-a716-446655440000"

    # First fetchrow: no mapping
    # Second fetchrow: legacy profile found
    pool.fetchrow.side_effect = [None, {"id": legacy_uuid}]
    pool.execute = AsyncMock()

    result = await resolve_internal_user_id(pool, "user_workos_123", "Alice@Example.com")

    assert result == str(legacy_uuid)
    assert pool.execute.call_count == 1


@pytest.mark.asyncio
async def test_resolve_internal_user_id_brand_new_user() -> None:
    """Generates new UUID for users with no legacy profile."""
    pool = AsyncMock()
    pool.fetchrow.side_effect = [None, None]  # No mapping, no legacy profile
    pool.execute = AsyncMock()

    result = await resolve_internal_user_id(pool, "user_workos_456", "newuser@example.com")

    # Should be a valid UUID string
    import uuid

    uuid.UUID(result)  # Will raise if not valid UUID
    assert pool.execute.call_count == 1


@pytest.mark.asyncio
async def test_get_identity_map_entry_returns_normalized_values() -> None:
    pool = AsyncMock()
    pool.fetchrow.return_value = {
        "legacy_user_id": "550e8400-e29b-41d4-a716-446655440000",
        "email": "User@Example.com",
    }

    result = await get_identity_map_entry(pool, "user_workos_123")

    assert result == {
        "legacy_user_id": "550e8400-e29b-41d4-a716-446655440000",
        "email": "user@example.com",
    }
