"""M11 Incremental topology refresh preview, atomic commit, and node health acknowledgment routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Theme
from ..schemas import (
    EntityHealthPatchIn,
    EntityHealthPatchOut,
    TopologyRefreshCommitIn,
    TopologyRefreshCommitOut,
    TopologyRefreshPreviewIn,
    TopologyRefreshPreviewOut,
)
from ..services.topology_refresh_service import (
    build_topology_refresh_preview,
    commit_topology_refresh,
    patch_theme_entity_health,
)

router = APIRouter(prefix="/api", tags=["topology"])


def _get_theme_or_404(db: Session, slug: str) -> Theme:
    theme = db.scalar(select(Theme).where(Theme.slug == slug))
    if theme is None:
        raise HTTPException(status_code=404, detail=f"Theme '{slug}' not found")
    return theme


@router.post("/themes/{slug}/topology/refresh-preview", response_model=TopologyRefreshPreviewOut)
def post_topology_refresh_preview(
    slug: str,
    payload: TopologyRefreshPreviewIn | None = None,
    db: Session = Depends(get_db),
) -> TopologyRefreshPreviewOut:
    theme = _get_theme_or_404(db, slug)
    req = payload or TopologyRefreshPreviewIn()
    try:
        return build_topology_refresh_preview(db, theme, force_compare=req.force_compare)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/themes/{slug}/topology/refresh-commit", response_model=TopologyRefreshCommitOut)
def post_topology_refresh_commit(
    slug: str,
    payload: TopologyRefreshCommitIn,
    db: Session = Depends(get_db),
) -> TopologyRefreshCommitOut:
    theme = _get_theme_or_404(db, slug)
    try:
        return commit_topology_refresh(db, theme, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/themes/{slug}/entities/{entity_id}/health", response_model=EntityHealthPatchOut)
def patch_entity_health_status(
    slug: str,
    entity_id: int,
    payload: EntityHealthPatchIn,
    db: Session = Depends(get_db),
) -> EntityHealthPatchOut:
    theme = _get_theme_or_404(db, slug)
    try:
        return patch_theme_entity_health(db, theme, entity_id, payload.health_status)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
