import pytest
from unittest.mock import MagicMock

from apps.agent.api import routes


class DummyWebSocket:
    def __init__(self) -> None:
        self.payloads: list[dict[str, str]] = []
        self.calls = 0

    async def send_json(self, payload: dict[str, str]) -> None:
        self.calls += 1
        if self.calls > 1:
            raise RuntimeError("Unexpected ASGI message 'websocket.send'")
        self.payloads.append(payload)


@pytest.mark.asyncio
async def test_send_ws_events_stops_on_send_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    async def fake_poll_run_events(**_: object):
        yield {"type": "status"}
        yield {"type": "run_event"}

    monkeypatch.setattr(routes, "_poll_run_events", fake_poll_run_events)

    websocket = DummyWebSocket()
    await routes._send_ws_events(
        websocket=websocket,
        registry=MagicMock(),
        run_id="run-id",
        run_dir=tmp_path,
    )

    assert websocket.payloads == [{"type": "status"}]
