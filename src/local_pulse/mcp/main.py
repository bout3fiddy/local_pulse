"""Local Pulse MCP service entrypoint."""

import sys
from contextlib import asynccontextmanager

from dotenv import load_dotenv

if "pytest" not in sys.modules:
    load_dotenv()

from local_pulse.backend.database import db as frontend_db
from local_pulse.mcp.api.routes import router
from local_pulse.shared.fastapi_app import configure_logging, create_app

configure_logging()


@asynccontextmanager
async def lifespan(_app: object):
    await frontend_db.connect()
    try:
        yield
    finally:
        await frontend_db.disconnect()


app = create_app(
    title="Local Pulse MCP Service",
    description="MCP Streamable HTTP interface for Local Pulse tools.",
    version="0.1.0",
    service_name="mcp",
    enable_cors=True,
    cors_origins=["https://localpulse.nl", "https://staging.localpulse.nl"],
    lifespan=lifespan,
)
app.include_router(router)
