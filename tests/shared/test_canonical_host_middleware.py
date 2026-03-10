"""Tests for CanonicalHostMiddleware (www ↔ non-www redirect)."""

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from local_pulse.shared.public_runtime import CanonicalHostMiddleware


def _build_app(site_url: str) -> FastAPI:
    app = FastAPI()
    app.add_middleware(CanonicalHostMiddleware, site_url=site_url)

    @app.get("/")
    async def root() -> dict[str, str]:
        return {"ok": "true"}

    @app.get("/events/e/test/")
    async def event() -> dict[str, str]:
        return {"event": "true"}

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


@pytest.mark.asyncio
async def test_redirects_www_to_non_www() -> None:
    app = _build_app("https://localpulse.nl")
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="https://www.localpulse.nl",
        follow_redirects=False,
    ) as client:
        response = await client.get("/")

    assert response.status_code == 301
    assert "localpulse.nl" in response.headers["location"]
    assert "www." not in response.headers["location"]


@pytest.mark.asyncio
async def test_redirects_non_www_to_www_when_canonical_is_www() -> None:
    app = _build_app("https://www.localpulse.nl")
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="https://localpulse.nl",
        follow_redirects=False,
    ) as client:
        response = await client.get("/")

    assert response.status_code == 301
    assert "www.localpulse.nl" in response.headers["location"]


@pytest.mark.asyncio
async def test_no_redirect_when_host_matches_canonical() -> None:
    app = _build_app("https://localpulse.nl")
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="https://localpulse.nl",
        follow_redirects=False,
    ) as client:
        response = await client.get("/", headers={"host": "localpulse.nl"})

    assert response.status_code == 200


@pytest.mark.asyncio
async def test_preserves_path_and_query_on_redirect() -> None:
    app = _build_app("https://localpulse.nl")
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="https://www.localpulse.nl",
        follow_redirects=False,
    ) as client:
        response = await client.get("/events/e/test/?q=music")

    assert response.status_code == 301
    location = response.headers["location"]
    assert "/events/e/test/" in location
    assert "q=music" in location


@pytest.mark.asyncio
async def test_redirect_uses_canonical_https_scheme_even_when_request_arrives_over_http() -> None:
    app = _build_app("https://localpulse.nl")
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://www.localpulse.nl",
        follow_redirects=False,
    ) as client:
        response = await client.get("/events/e/test/?q=music")

    assert response.status_code == 301
    assert response.headers["location"] == "https://localpulse.nl/events/e/test/?q=music"


@pytest.mark.asyncio
async def test_health_path_skips_canonical_redirect() -> None:
    app = _build_app("https://localpulse.nl")
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="https://internal.railway.app",
        follow_redirects=False,
    ) as client:
        response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
