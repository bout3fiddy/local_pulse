"""Authentication configuration and logout routes."""

import logging
from typing import Any

from fastapi import APIRouter, Response
from fastapi.responses import RedirectResponse

from local_pulse.public_runtime.config import get_auth_config_values
from local_pulse.shared.auth import get_auth_bypass_user
from local_pulse.shared.auth_config import build_auth_config_payload
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/api/auth/config")
async def get_auth_config() -> dict[str, Any]:
    """Get authentication configuration for frontend."""
    return build_auth_config_payload(
        values=get_auth_config_values(),
        bypass_user=get_auth_bypass_user(),
        bypass_token=settings.auth_bypass_token,
    )


@router.get("/auth/logout")
async def auth_logout() -> Response:
    """Log out: redirect to homepage."""
    return RedirectResponse(url="/", status_code=302)
