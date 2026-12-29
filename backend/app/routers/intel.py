"""M7 Free research intel & one-click evidence adoption endpoints."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..models import Entity, ResearchEvidence, Theme, ThemeEntity
from ..schemas import AdoptEvidenceIn, AdoptEvidenceOut, EntityCrossThemesOut, EntityIntelOut, ResearchEvidenceOut
from ..services.intel_service import (
    compute_evidence_freshness,
    fetch_entity_cross_themes,
    fetch_entity_intel,
)

router = APIRouter(prefix="/api", tags=["intel"])

VALID_INTEL_TYPES = frozenset({"reports", "news", "disclosures", "pre_st"})


@router.get("/entities/{entity_id}/intel", response_model=EntityIntelOut)
def get_entity_intel(
    entity_id: int,
    types: str = Query(default="reports,news,disclosures,pre_st"),
    force_refresh: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> EntityIntelOut:
    entity = db.get(Entity, entity_id)
    if entity is None:
        raise HTTPException(status_code=404, detail=f"Entity {entity_id} not found")

    requested = {t.strip().lower() for t in types.split(",") if t.strip()} & VALID_INTEL_TYPES
    if not requested:
        requested = set(VALID_INTEL_TYPES)

    return fetch_entity_intel(
        db,
        entity,
        requested_types=requested,
        force_refresh=force_refresh,
    )


@router.get("/entities/{entity_id}/cross-themes", response_model=EntityCrossThemesOut)
def get_entity_cross_themes(
    entity_id: int,
    include_external: bool = Query(default=False),
    force_refresh: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> EntityCrossThemesOut:
    entity = db.get(Entity, entity_id)
    if entity is None:
        raise HTTPException(status_code=404, detail=f"Entity {entity_id} not found")
    return fetch_entity_cross_themes(
        db,
        entity,
        include_external=include_external,
        force_refresh=force_refresh,
    )


@router.post("/themes/{slug}/entities/{entity_id}/evidences/adopt", response_model=AdoptEvidenceOut)
def adopt_research_evidence(
    slug: str,
    entity_id: int,
    payload: AdoptEvidenceIn,
    db: Session = Depends(get_db),
) -> AdoptEvidenceOut:
    theme = db.scalar(select(Theme).where(Theme.slug == slug))
    if theme is None:
        raise HTTPException(status_code=404, detail=f"Theme '{slug}' not found")

    te = db.scalar(
        select(ThemeEntity)
        .where(ThemeEntity.theme_id == theme.id, ThemeEntity.entity_id == entity_id)
        .options(selectinload(ThemeEntity.evidences))
    )
    if te is None:
        raise HTTPException(status_code=404, detail=f"Entity {entity_id} not found in theme '{slug}'")

    clean_title = payload.title.strip()
    clean_url = payload.url.strip() if payload.url and payload.url.strip() else None
    clean_date = payload.published_date.strip()[:20] if payload.published_date and payload.published_date.strip() else None
    clean_excerpt = payload.excerpt.strip()

    # Idempotent deduplication by exact URL or (title, published_date)
    for existing in te.evidences:
        same_url = bool(clean_url and existing.url and existing.url.strip() == clean_url)
        same_title_date = existing.title.strip() == clean_title and (existing.published_date or None) == clean_date
        if same_url or same_title_date:
            freshness, age_days = compute_evidence_freshness(existing.published_date)
            ev_out = ResearchEvidenceOut(
                id=existing.id,
                source_type=existing.source_type,
                title=existing.title,
                url=existing.url,
                excerpt=existing.excerpt,
                published_date=existing.published_date,
                freshness=freshness,  # type: ignore[arg-type]
                age_days=age_days,
            )
            return AdoptEvidenceOut(
                adopted=False,
                duplicate=True,
                evidence=ev_out,
                message="该条研究证据已收录，无需重复采纳",
            )

    new_ev = ResearchEvidence(
        theme_entity_id=te.id,
        source_type=payload.source_type,
        title=clean_title,
        url=clean_url,
        excerpt=clean_excerpt,
        published_date=clean_date,
    )
    db.add(new_ev)
    now = datetime.now(timezone.utc)
    te.updated_at = now
    theme.topology_updated_at = now
    theme.updated_at = now
    db.commit()
    db.refresh(new_ev)

    freshness, age_days = compute_evidence_freshness(new_ev.published_date)
    ev_out = ResearchEvidenceOut(
        id=new_ev.id,
        source_type=new_ev.source_type,
        title=new_ev.title,
        url=new_ev.url,
        excerpt=new_ev.excerpt,
        published_date=new_ev.published_date,
        freshness=freshness,  # type: ignore[arg-type]
        age_days=age_days,
    )
    return AdoptEvidenceOut(
        adopted=True,
        duplicate=False,
        evidence=ev_out,
        message="已采纳为可溯源研究证据并持久化入库",
    )
