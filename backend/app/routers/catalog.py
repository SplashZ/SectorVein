"""APIs for multi-channel sector catalog, 3-layer anti-abuse preflight, auto theme generation & deletion."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import (
    CatalogListOut,
    CatalogRefreshOut,
    PreflightRequestIn,
    PreflightResponseOut,
    ThemeDeleteOut,
    ThemeGenerateIn,
    ThemeGenerateOut,
)
from ..services.catalog_service import (
    CatalogRefreshInProgressError,
    GenerationInProgressError,
    delete_theme_by_slug,
    generate_theme_from_candidate,
    list_catalog_sectors,
    preflight_sector,
    refresh_sector_catalog,
)

router = APIRouter(prefix="/api", tags=["catalog"])


@router.get("/catalog/sectors", response_model=CatalogListOut)
def get_catalog_sectors(
    q: str | None = Query(default=None, max_length=60),
    limit: int = Query(default=80, ge=1, le=600),
    db: Session = Depends(get_db),
) -> CatalogListOut:
    return list_catalog_sectors(db, query=q, limit=limit)


@router.post("/catalog/refresh", response_model=CatalogRefreshOut)
def post_catalog_refresh(db: Session = Depends(get_db)) -> CatalogRefreshOut:
    try:
        return refresh_sector_catalog(db)
    except CatalogRefreshInProgressError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/themes/preflight", response_model=PreflightResponseOut)
def post_theme_preflight(
    payload: PreflightRequestIn,
    db: Session = Depends(get_db),
) -> PreflightResponseOut:
    return preflight_sector(
        db,
        query=payload.query,
        catalog_id=payload.catalog_id,
        force_remote=payload.force_remote,
    )


@router.post("/themes/generate", response_model=ThemeGenerateOut)
def post_theme_generate(
    payload: ThemeGenerateIn,
    db: Session = Depends(get_db),
) -> ThemeGenerateOut:
    try:
        return generate_theme_from_candidate(
            db,
            code=payload.code,
            name=payload.name,
            max_stocks=payload.max_stocks,
            sync_market=payload.sync_market,
        )
    except GenerationInProgressError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.delete("/themes/{slug}", response_model=ThemeDeleteOut)
def delete_theme(
    slug: str,
    force: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> ThemeDeleteOut:
    try:
        return delete_theme_by_slug(db, slug, force=force)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
