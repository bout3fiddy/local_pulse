from __future__ import annotations

import pytest

from apps.agent.pipeline import pi_text_client
from apps.agent.pipeline import vision_tool


class StubStreamResponse:
    is_error = False
    status_code = 200

    async def __aenter__(self) -> "StubStreamResponse":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: object | None,
    ) -> bool:
        return False

    async def aread(self) -> bytes:
        return b""

    async def aiter_text(self):
        yield (
            'data: {"type":"response.completed","response":{"output_text":"ok"}}\n\n'
        )


def _build_stub_async_client(payloads: list[dict[str, object]]):
    class StubAsyncClient:
        def __init__(self, *args, **kwargs) -> None:
            _ = args
            _ = kwargs

        async def __aenter__(self) -> "StubAsyncClient":
            return self

        async def __aexit__(
            self,
            exc_type: type[BaseException] | None,
            exc: BaseException | None,
            tb: object | None,
        ) -> bool:
            return False

        def stream(self, method: str, url: str, json=None, headers=None):
            _ = method
            _ = url
            _ = headers
            payloads.append(json or {})
            return StubStreamResponse()

    return StubAsyncClient


@pytest.mark.asyncio
async def test_pi_text_codex_omits_token_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    payloads: list[dict[str, object]] = []
    monkeypatch.setattr(
        pi_text_client.httpx, "AsyncClient", _build_stub_async_client(payloads)
    )

    result = await pi_text_client._call_openai_codex_text(
        api_key="token",
        account_id="acct",
        model="gpt-5.2",
        prompt="hello",
        max_tokens=256,
        temperature=0.2,
        timeout_seconds=1.0,
    )

    assert result == "ok"
    assert payloads
    payload = payloads[0]
    assert "max_tokens" not in payload
    assert "max_output_tokens" not in payload
    assert "response_format" not in payload
    assert "temperature" not in payload


@pytest.mark.asyncio
async def test_vision_codex_omits_token_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    payloads: list[dict[str, object]] = []
    monkeypatch.setattr(vision_tool.httpx, "AsyncClient", _build_stub_async_client(payloads))

    result = await vision_tool._call_openai_codex(
        api_key="token",
        account_id="acct",
        model="gpt-5.2",
        prompt="hello",
        base64_image="dGVzdA==",
        max_tokens=512,
        temperature=0.1,
        timeout_seconds=1.0,
    )

    assert result == "ok"
    assert payloads
    payload = payloads[0]
    assert "max_tokens" not in payload
    assert "max_output_tokens" not in payload
    assert "response_format" not in payload
    assert "temperature" not in payload
