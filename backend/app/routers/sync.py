"""Sync trigger and status endpoints for market snapshots and financial reports."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import SyncLogOut, SyncStatusOut, SyncTriggerRequest
from ..services.sync_service import (
    SyncInProgressError,
    get_latest_sync_status,
    sync_financial_reports,
    sync_market_snapshots,
)

router = APIRouter(prefix="/api/sync", tags=["sync"])


@router.post("/market", response_model=SyncLogOut)
def trigger_market_sync(
    payload: SyncTriggerRequest | None = None,
    db: Session = Depends(get_db),
) -> SyncLogOut:
    req = payload or SyncTriggerRequest()
    try:
        return sync_market_snapshots(
            db,
            theme_slug=req.theme_slug,
            stock_codes=req.stock_codes,
        )
    except SyncInProgressError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/financials", response_model=SyncLogOut)
def trigger_financials_sync(
    payload: SyncTriggerRequest | None = None,
    db: Session = Depends(get_db),
) -> SyncLogOut:
    req = payload or SyncTriggerRequest()
    try:
        return sync_financial_reports(
            db,
            theme_slug=req.theme_slug,
            stock_codes=req.stock_codes,
        )
    except SyncInProgressError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/status", response_model=SyncStatusOut)
def get_sync_status(db: Session = Depends(get_db)) -> SyncStatusOut:
    return get_latest_sync_status(db)
