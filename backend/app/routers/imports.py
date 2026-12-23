"""M8 Bulk smart import endpoints: capabilities, text/CSV/Excel/image preview, and batch commit."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Theme
from ..schemas import (
    BulkImportCommitIn,
    BulkImportCommitOut,
    BulkImportPreviewOut,
    BulkImportTextPreviewIn,
    ImportCapabilitiesOut,
)
from ..services.import_service import (
    MAX_FILE_BYTES,
    MAX_IMAGE_BYTES,
    build_bulk_import_preview,
    commit_bulk_import,
    get_import_capabilities,
    parse_raw_rows_from_file,
    parse_raw_rows_from_text,
    preview_image_import,
)

router = APIRouter(prefix="/api", tags=["bulk-import"])


def _get_theme_or_404(db: Session, slug: str) -> Theme:
    theme = db.scalar(select(Theme).where(Theme.slug == slug))
    if theme is None:
        raise HTTPException(status_code=404, detail=f"Theme '{slug}' not found")
    return theme


@router.get("/import/capabilities", response_model=ImportCapabilitiesOut)
def get_capabilities() -> ImportCapabilitiesOut:
    return get_import_capabilities()


@router.post("/themes/{slug}/import/preview-text", response_model=BulkImportPreviewOut)
def preview_text_import(
    slug: str,
    payload: BulkImportTextPreviewIn,
    db: Session = Depends(get_db),
) -> BulkImportPreviewOut:
    theme = _get_theme_or_404(db, slug)
    try:
        raw_rows = parse_raw_rows_from_text(payload.text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return build_bulk_import_preview(db, theme, raw_rows, source_kind="text")


@router.post("/themes/{slug}/import/preview-file", response_model=BulkImportPreviewOut)
async def preview_file_import(
    slug: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> BulkImportPreviewOut:
    theme = _get_theme_or_404(db, slug)
    content = await file.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(status_code=400, detail=f"文件超过 {MAX_FILE_BYTES // (1024 * 1024)}MB 限制")
    try:
        raw_rows = parse_raw_rows_from_file(content, filename=file.filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return build_bulk_import_preview(db, theme, raw_rows, source_kind="file")


@router.post("/themes/{slug}/import/preview-image", response_model=BulkImportPreviewOut)
async def preview_screenshot_import(
    slug: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> BulkImportPreviewOut:
    theme = _get_theme_or_404(db, slug)
    content = await file.read(MAX_IMAGE_BYTES + 1)
    if len(content) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=400, detail=f"图片超过 {MAX_IMAGE_BYTES // (1024 * 1024)}MB 限制")
    mime_type = file.content_type or ""
    try:
        return preview_image_import(db, theme, content, mime_type)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/themes/{slug}/import/commit", response_model=BulkImportCommitOut)
def commit_theme_bulk_import(
    slug: str,
    payload: BulkImportCommitIn,
    db: Session = Depends(get_db),
) -> BulkImportCommitOut:
    theme = _get_theme_or_404(db, slug)
    return commit_bulk_import(db, theme, payload)
