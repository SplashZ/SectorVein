"""Async sync task APIs (202/409 + snapshot polling + SSE) & system health diagnostics."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, sessionmaker

from ..config import bypass_proxy_for_cn_data, jys_chain_repo_path
from ..database import DEFAULT_DB_PATH, get_db
from ..models import Entity, SectorCatalog, Theme
from ..schemas import (
    AsyncSyncTaskIn,
    AsyncTaskOut,
    DiagnosticCheckOut,
    ProviderCircuitStateOut,
    ProviderRunOut,
    SystemDiagnosticsOut,
)
from ..services.http_client import get_all_circuit_breaker_states, get_recent_provider_runs
from ..services.task_manager import (
    ActiveTaskConflictError,
    get_task_snapshot,
    list_active_tasks,
    stream_task_sse,
    submit_sync_task,
)

router = APIRouter(prefix="/api", tags=["tasks-and-system"])


def _session_factory_from_db(db: Session) -> sessionmaker[Session]:
    bind = db.get_bind()
    return sessionmaker(bind=bind, autoflush=False, autocommit=False, expire_on_commit=False)


@router.post(
    "/tasks/sync",
    response_model=AsyncTaskOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_async_sync_task(
    payload: AsyncSyncTaskIn,
    db: Session = Depends(get_db),
):
    factory = _session_factory_from_db(db)
    try:
        return submit_sync_task(
            db,
            task_type=payload.task_type,
            theme_slug=payload.theme_slug,
            stock_codes=payload.stock_codes,
            include_market=payload.include_market,
            financials_mode=payload.financials_mode,
            session_factory=factory,
        )
    except ActiveTaskConflictError as exc:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "detail": str(exc),
                "active_task_id": exc.active_task_id,
            },
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/tasks/active", response_model=list[AsyncTaskOut])
def get_active_sync_tasks(db: Session = Depends(get_db)) -> list[AsyncTaskOut]:
    return list_active_tasks(db)


@router.get("/tasks/{task_id}", response_model=AsyncTaskOut)
def get_async_task_status(task_id: str, db: Session = Depends(get_db)) -> AsyncTaskOut:
    snap = get_task_snapshot(db, task_id)
    if snap is None:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found")
    return snap


@router.get("/tasks/{task_id}/stream")
async def stream_async_task(task_id: str, db: Session = Depends(get_db)) -> StreamingResponse:
    snap = get_task_snapshot(db, task_id)
    if snap is None:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found")
    factory = _session_factory_from_db(db)
    return StreamingResponse(
        stream_task_sse(task_id, session_factory=factory),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def build_system_diagnostics(db: Session, *, app_version: str = "1.7.0-m11") -> SystemDiagnosticsOut:
    """Assemble offline redacted health checks, provider breakers, and recent run logs."""
    checks: list[DiagnosticCheckOut] = []

    # 1. Database & WAL health
    try:
        themes_cnt = db.scalar(select(func.count(Theme.id))) or 0
        entities_cnt = db.scalar(select(func.count(Entity.id))) or 0
        catalog_cnt = db.scalar(select(func.count(SectorCatalog.id))) or 0
        journal_mode = ""
        if str(db.get_bind().url).startswith("sqlite"):
            row = db.execute(text("PRAGMA journal_mode")).fetchone()
            journal_mode = str(row[0]).upper() if row else ""
        checks.append(
            DiagnosticCheckOut(
                name="database",
                status="OK",
                detail=f"SQLite 正常（{themes_cnt} 板块 · {entities_cnt} 标的 · {catalog_cnt} 目录项"
                + (f" · {journal_mode}" if journal_mode else "")
                + "）",
            )
        )
    except Exception as exc:  # noqa: BLE001
        checks.append(DiagnosticCheckOut(name="database", status="ERROR", detail=f"数据库异常: {type(exc).__name__}"))

    # 2. Data directory writability
    data_dir = Path(DEFAULT_DB_PATH).parent
    if data_dir.exists() and os.access(data_dir, os.W_OK):
        checks.append(DiagnosticCheckOut(name="storage_writable", status="OK", detail="本地数据目录读写权限正常"))
    else:
        checks.append(DiagnosticCheckOut(name="storage_writable", status="WARN", detail="默认数据目录不可写或尚未初始化"))

    # 3. jys-chain isolated .venv readiness (no absolute path leak)
    jys_repo = jys_chain_repo_path()
    jys_py_exists = (jys_repo / ".venv" / "Scripts" / "python.exe").exists() or (
        jys_repo / ".venv" / "bin" / "python"
    ).exists()
    checks.append(
        DiagnosticCheckOut(
            name="industry_chain_adapter",
            status="OK" if jys_py_exists else "WARN",
            detail="产业链采集子进程环境就绪" if jys_py_exists else "未检测到产业链采集独立虚拟环境（仅影响联网新建板块）",
        )
    )

    # 4. Domestic proxy bypass flag
    bypass = bypass_proxy_for_cn_data()
    checks.append(
        DiagnosticCheckOut(
            name="cn_network_mode",
            status="OK",
            detail="国内财经源直连模式（已绕过系统代理）" if bypass else "跟随系统网络/代理环境（可在 .env 配置直连切换）",
        )
    )

    breakers_raw = get_all_circuit_breaker_states()
    open_breakers = [b["host_key"] for b in breakers_raw if b["state"] == "OPEN"]
    if open_breakers:
        checks.append(
            DiagnosticCheckOut(
                name="provider_breakers",
                status="WARN",
                detail=f"存在熔断冷却中的上游桶：{', '.join(open_breakers)}（冷却结束后自动半开探测）",
            )
        )
    else:
        checks.append(DiagnosticCheckOut(name="provider_breakers", status="OK", detail="所有上游数据源熔断器状态正常"))

    overall = "OK"
    if any(c.status == "ERROR" for c in checks):
        overall = "ERROR"
    elif any(c.status == "WARN" for c in checks):
        overall = "WARN"

    return SystemDiagnosticsOut(
        version=app_version,
        overall_status=overall,
        checks=checks,
        circuit_breakers=[ProviderCircuitStateOut(**b) for b in breakers_raw],
        recent_provider_runs=[ProviderRunOut(**r) for r in get_recent_provider_runs(20)],
        active_tasks=list_active_tasks(db),
    )


@router.get("/system/diagnostics", response_model=SystemDiagnosticsOut)
def get_system_diagnostics(db: Session = Depends(get_db)) -> SystemDiagnosticsOut:
    return build_system_diagnostics(db)
