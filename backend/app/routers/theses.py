"""M9 Investment Thesis Tracking & Fixed-Horizon (1M / 3M / 6M) Review APIs."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Entity, InvestmentThesis, Theme, ThemeEntity
from ..schemas import ThesisCreateIn, ThesisOut, ThesisUpdateIn
from ..services.thesis_service import (
    create_thesis,
    evaluate_thesis_reviews,
    thesis_to_out,
    update_thesis,
)

router = APIRouter(prefix="/api", tags=["theses"])


@router.get("/themes/{slug}/entities/{entity_id}/theses", response_model=list[ThesisOut])
def list_entity_theses(
    slug: str,
    entity_id: int,
    db: Session = Depends(get_db),
) -> list[ThesisOut]:
    theme = db.scalar(select(Theme).where(Theme.slug == slug))
    if theme is None:
        raise HTTPException(status_code=404, detail=f"Theme '{slug}' not found")
    ent = db.scalar(select(Entity).where(Entity.id == entity_id))
    if ent is None:
        raise HTTPException(status_code=404, detail=f"Entity {entity_id} not found")

    rows = db.scalars(
        select(InvestmentThesis)
        .where(
            InvestmentThesis.theme_id == theme.id,
            InvestmentThesis.entity_id == entity_id,
        )
        .order_by(InvestmentThesis.opened_date.desc(), InvestmentThesis.id.desc())
    ).all()
    return [thesis_to_out(row, ent) for row in rows]


@router.post(
    "/themes/{slug}/entities/{entity_id}/theses",
    response_model=ThesisOut,
    status_code=status.HTTP_201_CREATED,
)
def create_entity_thesis(
    slug: str,
    entity_id: int,
    payload: ThesisCreateIn,
    db: Session = Depends(get_db),
) -> ThesisOut:
    theme = db.scalar(select(Theme).where(Theme.slug == slug))
    if theme is None:
        raise HTTPException(status_code=404, detail=f"Theme '{slug}' not found")
    te = db.scalar(
        select(ThemeEntity).where(
            ThemeEntity.theme_id == theme.id,
            ThemeEntity.entity_id == entity_id,
        )
    )
    if te is None:
        raise HTTPException(status_code=404, detail=f"Entity {entity_id} not found in theme '{slug}'")
    ent = db.scalar(select(Entity).where(Entity.id == entity_id))
    if ent is None:
        raise HTTPException(status_code=404, detail=f"Entity {entity_id} not found")
    try:
        return create_thesis(db, theme, ent, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/theses/{thesis_id}/review", response_model=ThesisOut)
def trigger_thesis_review(
    thesis_id: int,
    db: Session = Depends(get_db),
) -> ThesisOut:
    thesis = db.scalar(select(InvestmentThesis).where(InvestmentThesis.id == thesis_id))
    if thesis is None:
        raise HTTPException(status_code=404, detail=f"Thesis {thesis_id} not found")
    ent = db.scalar(select(Entity).where(Entity.id == thesis.entity_id))
    if ent is None:
        raise HTTPException(status_code=404, detail=f"Entity {thesis.entity_id} not found")
    return evaluate_thesis_reviews(db, thesis, ent)


@router.patch("/theses/{thesis_id}", response_model=ThesisOut)
def patch_thesis(
    thesis_id: int,
    payload: ThesisUpdateIn,
    db: Session = Depends(get_db),
) -> ThesisOut:
    thesis = db.scalar(select(InvestmentThesis).where(InvestmentThesis.id == thesis_id))
    if thesis is None:
        raise HTTPException(status_code=404, detail=f"Thesis {thesis_id} not found")
    ent = db.scalar(select(Entity).where(Entity.id == thesis.entity_id))
    if ent is None:
        raise HTTPException(status_code=404, detail=f"Entity {thesis.entity_id} not found")
    return update_thesis(db, thesis, ent, payload)


@router.delete("/theses/{thesis_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_thesis(
    thesis_id: int,
    db: Session = Depends(get_db),
) -> Response:
    thesis = db.scalar(select(InvestmentThesis).where(InvestmentThesis.id == thesis_id))
    if thesis is None:
        raise HTTPException(status_code=404, detail=f"Thesis {thesis_id} not found")
    db.delete(thesis)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
