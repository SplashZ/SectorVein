"""M10 Anti-Hallucination Report Audit & Optional AI Research Extraction APIs."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..models import Entity, Theme, ThemeEntity
from ..schemas import (
    AiApplyDraftIn,
    AiApplyDraftOut,
    AiCapabilitiesOut,
    AiExtractIn,
    AiExtractOut,
    ReportAuditOut,
    ReportAuditTextIn,
)
from ..services.ai_extractor import (
    apply_ai_research_draft,
    extract_ai_research_draft,
    extract_text_from_pdf_bytes,
    get_ai_capabilities,
)
from ..services.report_audit import audit_research_payload

router = APIRouter(prefix="/api", tags=["ai-and-audit"])


def _resolve_theme_entity(db: Session, slug: str, entity_id: int) -> tuple[Theme, ThemeEntity, Entity]:
    theme = db.scalar(select(Theme).where(Theme.slug == slug))
    if theme is None:
        raise HTTPException(status_code=404, detail=f"Theme '{slug}' not found")
    te = db.scalar(
        select(ThemeEntity)
        .where(ThemeEntity.theme_id == theme.id, ThemeEntity.entity_id == entity_id)
        .options(
            selectinload(ThemeEntity.entity),
            selectinload(ThemeEntity.products),
            selectinload(ThemeEntity.evidences),
        )
    )
    if te is None:
        raise HTTPException(status_code=404, detail=f"Entity {entity_id} not found in theme '{slug}'")
    return theme, te, te.entity


@router.get("/ai/capabilities", response_model=AiCapabilitiesOut)
def read_ai_capabilities() -> AiCapabilitiesOut:
    return get_ai_capabilities()


@router.post("/themes/{slug}/entities/{entity_id}/audit-text", response_model=ReportAuditOut)
def audit_entity_report_text(
    slug: str,
    entity_id: int,
    payload: ReportAuditTextIn,
    db: Session = Depends(get_db),
) -> ReportAuditOut:
    _theme, _te, entity = _resolve_theme_entity(db, slug, entity_id)
    return audit_research_payload(db, entity, raw_text=payload.text)


@router.post("/themes/{slug}/entities/{entity_id}/ai-extract", response_model=AiExtractOut)
def ai_extract_from_text(
    slug: str,
    entity_id: int,
    payload: AiExtractIn,
    db: Session = Depends(get_db),
) -> AiExtractOut:
    theme, te, entity = _resolve_theme_entity(db, slug, entity_id)
    try:
        return extract_ai_research_draft(
            db,
            theme,
            te,
            entity,
            payload.text,
            source_title=payload.source_title,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/themes/{slug}/entities/{entity_id}/ai-extract-pdf", response_model=AiExtractOut)
async def ai_extract_from_pdf(
    slug: str,
    entity_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> AiExtractOut:
    theme, te, entity = _resolve_theme_entity(db, slug, entity_id)
    raw_bytes = await file.read()
    try:
        extracted_text = extract_text_from_pdf_bytes(raw_bytes)
        return extract_ai_research_draft(
            db,
            theme,
            te,
            entity,
            extracted_text,
            source_title=file.filename,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/themes/{slug}/entities/{entity_id}/ai-apply", response_model=AiApplyDraftOut)
def ai_apply_draft(
    slug: str,
    entity_id: int,
    payload: AiApplyDraftIn,
    db: Session = Depends(get_db),
) -> AiApplyDraftOut:
    _theme, te, entity = _resolve_theme_entity(db, slug, entity_id)
    try:
        return apply_ai_research_draft(db, te, entity, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
