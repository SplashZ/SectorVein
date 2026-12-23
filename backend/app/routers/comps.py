"""M9 Institutional A-Share Segment Comps API."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Theme
from ..schemas import ThemeCompsOut
from ..services.comps_service import build_theme_comps

router = APIRouter(prefix="/api", tags=["comps"])


@router.get("/themes/{slug}/comps", response_model=ThemeCompsOut)
def get_theme_comps(
    slug: str,
    sub_segment: str | None = Query(default=None),
    layer_code: str | None = Query(default=None),
    entity_ids: str | None = Query(default=None, description="Comma-separated entity IDs"),
    db: Session = Depends(get_db),
) -> ThemeCompsOut:
    theme = db.scalar(select(Theme).where(Theme.slug == slug))
    if theme is None:
        raise HTTPException(status_code=404, detail=f"Theme '{slug}' not found")

    parsed_ids: list[int] | None = None
    if entity_ids and entity_ids.strip():
        parsed_ids = []
        for token in entity_ids.split(","):
            t = token.strip()
            if not t:
                continue
            if not t.isdigit():
                raise HTTPException(status_code=400, detail=f"Invalid entity_id '{t}'")
            parsed_ids.append(int(t))

    return build_theme_comps(
        db,
        theme,
        sub_segment=sub_segment,
        layer_code=layer_code,
        entity_ids=parsed_ids,
    )
