"""Static asset helper routes."""

from fastapi import APIRouter
from starlette.responses import Response

router = APIRouter()


@router.get("/favicon.ico")
async def favicon() -> Response:
    """Return 204 to suppress favicon 404s."""
    return Response(status_code=204)
