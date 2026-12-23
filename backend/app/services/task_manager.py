"""Background async sync task manager with persistent state, 409 dedup & SSE fan-out."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import logging
import queue
import threading
from typing import Any, AsyncIterator, Callable, Sequence
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ..database import SessionLocal
from ..models import AsyncTaskRecord
from ..schemas import AsyncTaskOut
from .http_client import sanitize_diagnostic_text
from .sync_service import (
    SyncInProgressError,
    sync_financial_reports,
    sync_market_snapshots,
)

logger = logging.getLogger(__name__)

TERMINAL_STATUSES = frozenset({"SUCCESS", "PARTIAL", "FAILED"})
ACTIVE_STATUSES = frozenset({"PENDING", "RUNNING"})

_SUBMIT_LOCK = threading.Lock()
_SUBSCRIBERS_LOCK = threading.Lock()
_SUBSCRIBERS: dict[str, list[queue.Queue[tuple[str, dict[str, Any]]]]] = {}


class ActiveTaskConflictError(RuntimeError):
    """Raised when an identical sync task is already PENDING or RUNNING."""

    def __init__(self, active_task_id: str, message: str) -> None:
        self.active_task_id = active_task_id
        super().__init__(message)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _safe_json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        return [str(item) for item in parsed] if isinstance(parsed, list) else []
    except json.JSONDecodeError:
        return []


def to_task_out(rec: AsyncTaskRecord) -> AsyncTaskOut:
    return AsyncTaskOut(
        task_id=rec.task_id,
        task_type=rec.task_type,
        theme_slug=rec.theme_slug,
        status=rec.status,
        total_count=rec.total_count,
        completed_count=rec.completed_count,
        success_count=rec.success_count,
        failed_items=_safe_json_list(rec.failed_items_json),
        current_item=rec.current_item,
        provider_used=rec.provider_used,
        message=rec.message,
        created_at=rec.created_at,
        started_at=rec.started_at,
        finished_at=rec.finished_at,
        updated_at=rec.updated_at,
    )


def _publish(task_id: str, event_name: str, payload: dict[str, Any]) -> None:
    with _SUBSCRIBERS_LOCK:
        queues = list(_SUBSCRIBERS.get(task_id, ()))
    for q in queues:
        try:
            q.put_nowait((event_name, payload))
        except queue.Full:
            # Drop stale intermediate progress if slow consumer falls behind; latest snapshot wins
            try:
                q.get_nowait()
                q.put_nowait((event_name, payload))
            except queue.Empty:
                pass


def _register_subscriber(task_id: str) -> queue.Queue[tuple[str, dict[str, Any]]]:
    q: queue.Queue[tuple[str, dict[str, Any]]] = queue.Queue(maxsize=64)
    with _SUBSCRIBERS_LOCK:
        _SUBSCRIBERS.setdefault(task_id, []).append(q)
    return q


def _unregister_subscriber(task_id: str, q: queue.Queue[tuple[str, dict[str, Any]]]) -> None:
    with _SUBSCRIBERS_LOCK:
        subs = _SUBSCRIBERS.get(task_id)
        if not subs:
            return
        try:
            subs.remove(q)
        except ValueError:
            pass
        if not subs:
            _SUBSCRIBERS.pop(task_id, None)


def recover_interrupted_tasks(db: Session) -> int:
    """Mark leftover PENDING/RUNNING tasks from a prior process crash as FAILED on startup."""
    stale = list(
        db.scalars(select(AsyncTaskRecord).where(AsyncTaskRecord.status.in_(ACTIVE_STATUSES))).all()
    )
    if not stale:
        return 0
    now = _utcnow()
    for rec in stale:
        rec.status = "FAILED"
        rec.finished_at = now
        rec.updated_at = now
        rec.message = "服务重启导致上次后台同步任务中断，请重新发起"
    db.commit()
    return len(stale)


def get_task_snapshot(db: Session, task_id: str) -> AsyncTaskOut | None:
    rec = db.get(AsyncTaskRecord, task_id)
    return to_task_out(rec) if rec is not None else None


def list_active_tasks(db: Session) -> list[AsyncTaskOut]:
    rows = db.scalars(
        select(AsyncTaskRecord)
        .where(AsyncTaskRecord.status.in_(ACTIVE_STATUSES))
        .order_by(AsyncTaskRecord.created_at.desc())
    ).all()
    return [to_task_out(r) for r in rows]


def submit_sync_task(
    db: Session,
    *,
    task_type: str,
    theme_slug: str | None = None,
    stock_codes: Sequence[str] | None = None,
    session_factory: sessionmaker[Session] | None = None,
    market_runner: Callable[..., Any] | None = None,
    financials_runner: Callable[..., Any] | None = None,
) -> AsyncTaskOut:
    """Enqueue an async MARKET or FINANCIALS sync task; raises ActiveTaskConflictError on duplicate."""
    normalized_type = task_type.upper()
    if normalized_type not in {"MARKET", "FINANCIALS"}:
        raise ValueError(f"Unsupported task_type: {task_type}")

    with _SUBMIT_LOCK:
        existing = db.scalar(
            select(AsyncTaskRecord)
            .where(
                AsyncTaskRecord.task_type == normalized_type,
                AsyncTaskRecord.status.in_(ACTIVE_STATUSES),
            )
            .order_by(AsyncTaskRecord.created_at.desc())
            .limit(1)
        )
        if existing is not None:
            label = "行情" if normalized_type == "MARKET" else "财报"
            raise ActiveTaskConflictError(
                existing.task_id,
                f"{label}同步任务正在进行中（可自动续接进度）",
            )

        task_id = f"{normalized_type.lower()}_{uuid.uuid4().hex[:12]}"
        now = _utcnow()
        rec = AsyncTaskRecord(
            task_id=task_id,
            task_type=normalized_type,
            theme_slug=theme_slug,
            status="PENDING",
            total_count=0,
            completed_count=0,
            success_count=0,
            failed_items_json="[]",
            current_item="已加入队列...",
            provider_used="",
            message="同步任务已创建，正在启动...",
            created_at=now,
            updated_at=now,
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)
        initial_out = to_task_out(rec)

    factory = session_factory or SessionLocal
    codes_list = list(stock_codes) if stock_codes else None

    def _worker() -> None:
        with factory() as worker_db:
            task_row = worker_db.get(AsyncTaskRecord, task_id)
            if task_row is None:
                return
            task_row.status = "RUNNING"
            task_row.started_at = _utcnow()
            task_row.updated_at = task_row.started_at
            task_row.message = "正在执行同步..."
            worker_db.commit()
            _publish(task_id, "progress", to_task_out(task_row).model_dump(mode="json"))

            def _on_progress(
                completed: int,
                total: int,
                success: int,
                current_item: str | None,
                provider: str,
            ) -> None:
                row = worker_db.get(AsyncTaskRecord, task_id)
                if row is None:
                    return
                row.total_count = total
                row.completed_count = completed
                row.success_count = success
                row.current_item = current_item
                if provider:
                    row.provider_used = provider
                row.message = f"正在同步 {completed}/{total}（{current_item or ''}）" if total > 0 else "正在同步..."
                row.updated_at = _utcnow()
                worker_db.commit()
                _publish(task_id, "progress", to_task_out(row).model_dump(mode="json"))

            try:
                if normalized_type == "MARKET":
                    runner = market_runner or sync_market_snapshots
                else:
                    runner = financials_runner or sync_financial_reports

                result = runner(
                    worker_db,
                    theme_slug=theme_slug,
                    stock_codes=codes_list,
                    progress_callback=_on_progress,
                )
                row = worker_db.get(AsyncTaskRecord, task_id)
                if row is None:
                    return
                row.status = result.status
                row.total_count = result.total_count
                row.completed_count = result.total_count
                row.success_count = result.success_count
                row.failed_items_json = json.dumps(result.failed_items, ensure_ascii=False)
                row.current_item = None
                row.provider_used = result.provider_used
                row.message = result.message
                row.finished_at = _utcnow()
                row.updated_at = row.finished_at
                worker_db.commit()
                terminal_event = "failed" if row.status == "FAILED" else "completed"
                _publish(task_id, terminal_event, to_task_out(row).model_dump(mode="json"))
            except SyncInProgressError as exc:
                row = worker_db.get(AsyncTaskRecord, task_id)
                if row is not None:
                    row.status = "FAILED"
                    row.message = str(exc)
                    row.finished_at = _utcnow()
                    row.updated_at = row.finished_at
                    worker_db.commit()
                    _publish(task_id, "failed", to_task_out(row).model_dump(mode="json"))
            except Exception as exc:  # noqa: BLE001
                logger.exception("Async sync task %s failed unexpectedly", task_id)
                row = worker_db.get(AsyncTaskRecord, task_id)
                if row is not None:
                    row.status = "FAILED"
                    row.message = f"后台同步异常：{sanitize_diagnostic_text(exc, max_length=160)}"
                    row.finished_at = _utcnow()
                    row.updated_at = row.finished_at
                    worker_db.commit()
                    _publish(task_id, "failed", to_task_out(row).model_dump(mode="json"))

    thread = threading.Thread(target=_worker, name=f"sync-task-{task_id}", daemon=True)
    thread.start()
    return initial_out


def _format_sse(event_name: str, data: dict[str, Any]) -> str:
    return f"event: {event_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def stream_task_sse(
    task_id: str,
    *,
    session_factory: sessionmaker[Session] | None = None,
    heartbeat_seconds: float = 15.0,
) -> AsyncIterator[str]:
    """Yield SSE frames for ``task_id``: immediate snapshot, live updates, heartbeats & terminal close."""
    factory = session_factory or SessionLocal
    sub_queue = _register_subscriber(task_id)
    try:
        with factory() as db:
            snap = get_task_snapshot(db, task_id)
        if snap is None:
            yield _format_sse("error", {"task_id": task_id, "message": "Task not found"})
            return

        payload = snap.model_dump(mode="json")
        yield _format_sse("snapshot", payload)
        if snap.status in TERMINAL_STATUSES:
            terminal_ev = "failed" if snap.status == "FAILED" else "completed"
            yield _format_sse(terminal_ev, payload)
            return

        loop = asyncio.get_running_loop()
        while True:
            try:
                event_name, event_data = await loop.run_in_executor(
                    None,
                    lambda: sub_queue.get(timeout=heartbeat_seconds),
                )
            except queue.Empty:
                # Re-check DB in case terminal state happened between snapshot & subscribe
                with factory() as db:
                    latest = get_task_snapshot(db, task_id)
                if latest is not None and latest.status in TERMINAL_STATUSES:
                    ev = "failed" if latest.status == "FAILED" else "completed"
                    yield _format_sse(ev, latest.model_dump(mode="json"))
                    return
                yield _format_sse("heartbeat", {"task_id": task_id, "ts": _utcnow().isoformat()})
                continue

            yield _format_sse(event_name, event_data)
            if event_name in {"completed", "failed"} or event_data.get("status") in TERMINAL_STATUSES:
                return
    finally:
        _unregister_subscriber(task_id, sub_queue)
