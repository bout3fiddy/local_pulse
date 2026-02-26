"""Poster Inspector API routes for browsing and inspecting poster data."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from local_pulse.admin_platform.analytics_platform.services.poster_inspector_service import (
    PosterInspectorService,
)
from local_pulse.admin_platform.api.auth import require_admin_user
from local_pulse.admin_platform.api.dependencies import get_poster_inspector_service
from local_pulse.admin_platform.models import PosterDetailResponse, PosterListResponse

router = APIRouter(prefix="/api/admin/posters", tags=["poster-inspector"])

ADMIN_USER_DEP = Depends(require_admin_user)
POSTER_INSPECTOR_DEP = Depends(get_poster_inspector_service)


@router.get("", response_model=PosterListResponse)
async def list_posters(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    status: str | None = Query(None, description="Filter by status"),
    search: str | None = Query(None, description="Search in poster ID, email, or text"),
    sort_by: str = Query("created_at", description="Sort field"),
    sort_order: str = Query("desc", description="Sort order (asc/desc)"),
    _user: dict = ADMIN_USER_DEP,
    service: PosterInspectorService = POSTER_INSPECTOR_DEP,
) -> PosterListResponse:
    """List posters with pagination, filtering, and search."""
    return await service.list_posters(
        page=page,
        page_size=page_size,
        status=status,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order,
    )


@router.get("/{poster_id}", response_model=PosterDetailResponse)
async def get_poster_detail(
    poster_id: str,
    _user: dict = ADMIN_USER_DEP,
    service: PosterInspectorService = POSTER_INSPECTOR_DEP,
) -> PosterDetailResponse:
    """Get full detail for a single poster including all processing data."""
    result = await service.get_poster_detail(poster_id)
    if not result:
        raise HTTPException(status_code=404, detail="Poster not found")
    return result
