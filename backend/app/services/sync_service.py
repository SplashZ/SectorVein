"""Orchestrates multi-source market & financial synchronization with fallback, isolation, progress hooks & locks."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import threading
import time
from typing import Callable, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import financial_sync_delay_seconds
from ..models import Entity, FinancialReport, MarketSnapshot, SyncLog, Theme, ThemeEntity
from ..schemas import SyncLogOut, SyncStatusOut
from .data_providers import (
    FinancialDataProvider,
    FinancialReportRecord,
    MarketDataProvider,
    MarketQuoteRecord,
    clean_float,
    default_financial_providers,
    default_market_providers,
)

logger = logging.getLogger(__name__)

_MARKET_SYNC_LOCK = threading.Lock()
_FINANCIALS_SYNC_LOCK = threading.Lock()

# (completed_count, total_count, success_count, current_item_label, provider_used)
ProgressCallback = Callable[[int, int, int, str | None, str], None]


class SyncInProgressError(RuntimeError):
    """Raised when a concurrent sync of the same type is already running."""


_PROVIDER_DISPLAY_NAMES = {
    "akshare_em": "东财主源",
    "tencent_qt": "腾讯行情",
    "akshare_sina": "新浪行情",
    "baostock": "Baostock",
}


def _summarize_fallback_toast(
    failed_providers: Sequence[str],
    provider_errors: Sequence[str],
    used_providers: Sequence[str],
) -> str:
    """Format a concise, user-friendly Chinese fallback notice without raw Python exception dumps."""
    primary_raw = failed_providers[0] if failed_providers else ""
    primary_label = _PROVIDER_DISPLAY_NAMES.get(primary_raw, primary_raw or "主源")
    err_blob = " ".join(provider_errors)
    if "CircuitBreakerOpenError" in err_blob:
        reason = f"{primary_label}限流冷却中"
    elif "Push2RateLimitError" in err_blob or "429" in err_blob or "限流" in err_blob:
        reason = f"{primary_label}触发限流"
    elif "Timeout" in err_blob or "timed out" in err_blob.lower():
        reason = f"{primary_label}请求超时"
    else:
        reason = f"{primary_label}暂不可用"

    fallback_labels = [_PROVIDER_DISPLAY_NAMES.get(p, p) for p in used_providers]
    fallback_str = "/".join(fallback_labels) if fallback_labels else "备用源"
    return f"（{reason}，已自动降级切换{fallback_str}）"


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


def _to_sync_log_out(log: SyncLog) -> SyncLogOut:
    return SyncLogOut(
        sync_type=log.sync_type,
        status=log.status,
        total_count=log.total_count,
        success_count=log.success_count,
        failed_items=_safe_json_list(log.failed_items_json),
        provider_used=log.provider_used,
        started_at=log.started_at,
        finished_at=log.finished_at,
        message=log.message,
    )


def _resolve_target_a_shares(
    db: Session,
    theme_slug: str | None = None,
    stock_codes: Sequence[str] | None = None,
) -> list[Entity]:
    stmt = select(Entity).where(Entity.entity_type == "A_SHARE", Entity.stock_code.is_not(None))
    if theme_slug:
        stmt = (
            stmt.join(ThemeEntity, ThemeEntity.entity_id == Entity.id)
            .join(Theme, Theme.id == ThemeEntity.theme_id)
            .where(Theme.slug == theme_slug)
        )
    if stock_codes:
        cleaned = [c.strip() for c in stock_codes if c and c.strip()]
        if cleaned:
            stmt = stmt.where(Entity.stock_code.in_(cleaned))
    stmt = stmt.order_by(Entity.id.asc())
    return list(db.scalars(stmt).all())


def _safe_progress(
    cb: ProgressCallback | None,
    completed: int,
    total: int,
    success: int,
    current_item: str | None,
    provider: str,
) -> None:
    if cb is None:
        return
    try:
        cb(completed, total, success, current_item, provider)
    except Exception as exc:  # noqa: BLE001
        logger.debug("Sync progress callback ignored error: %s", exc)


def sync_market_snapshots(
    db: Session,
    *,
    theme_slug: str | None = None,
    stock_codes: Sequence[str] | None = None,
    providers: Sequence[MarketDataProvider] | None = None,
    progress_callback: ProgressCallback | None = None,
) -> SyncLogOut:
    """Sync latest A-share daily quotes & valuations using multi-source fallback."""
    if not _MARKET_SYNC_LOCK.acquire(blocking=False):
        raise SyncInProgressError("行情同步正在进行中，请等待本次任务完成后再试")
    try:
        return _sync_market_snapshots_impl(
            db,
            theme_slug=theme_slug,
            stock_codes=stock_codes,
            providers=providers,
            progress_callback=progress_callback,
        )
    finally:
        _MARKET_SYNC_LOCK.release()


def _sync_market_snapshots_impl(
    db: Session,
    *,
    theme_slug: str | None = None,
    stock_codes: Sequence[str] | None = None,
    providers: Sequence[MarketDataProvider] | None = None,
    progress_callback: ProgressCallback | None = None,
) -> SyncLogOut:
    started_at = _utcnow()
    entities = _resolve_target_a_shares(db, theme_slug=theme_slug, stock_codes=stock_codes)
    code_to_entity = {e.stock_code: e for e in entities if e.stock_code}
    all_codes = list(code_to_entity.keys())
    total_count = len(all_codes)

    _safe_progress(progress_callback, 0, total_count, 0, "正在连接行情数据源...", "")

    provider_list = list(providers) if providers is not None else default_market_providers()
    fetched: dict[str, MarketQuoteRecord] = {}
    used_providers: list[str] = []
    provider_errors: list[str] = []
    failed_provider_names: list[str] = []

    remaining = list(all_codes)
    for provider in provider_list:
        if not remaining:
            break
        _safe_progress(
            progress_callback,
            len(fetched),
            total_count,
            len(fetched),
            f"正在拉取行情（{provider.name}）",
            ",".join(used_providers),
        )
        try:
            batch = provider.fetch_quotes(remaining)
        except Exception as exc:
            err_msg = f"{provider.name}: {type(exc).__name__}({exc})"
            logger.warning("Market provider failed: %s", err_msg)
            provider_errors.append(err_msg)
            failed_provider_names.append(provider.name)
            continue

        matched_here = 0
        for code in list(remaining):
            rec = batch.get(code)
            if rec is not None:
                if failed_provider_names and not rec.fallback_from:
                    rec.fallback_from = failed_provider_names[0]
                fetched[code] = rec
                remaining.remove(code)
                matched_here += 1
        if matched_here > 0:
            used_providers.append(provider.name)
        elif remaining:
            failed_provider_names.append(provider.name)

    success_count = 0
    failed_items: list[str] = []
    provider_label = ",".join(used_providers) if used_providers else "none"

    for idx, (code, ent) in enumerate(code_to_entity.items(), start=1):
        rec = fetched.get(code)
        if rec is None:
            failed_items.append(code)
            # Mark most recent cached snapshot as stale when live refresh misses this stock
            latest_cached = db.scalar(
                select(MarketSnapshot)
                .where(MarketSnapshot.entity_id == ent.id)
                .order_by(MarketSnapshot.trade_date.desc())
                .limit(1)
            )
            if latest_cached is not None:
                latest_cached.is_stale = True
            _safe_progress(progress_callback, idx, total_count, success_count, f"{ent.name}（未命中）", provider_label)
            continue

        close_price = clean_float(rec.close_price, allow_negative=False, allow_zero=False, round_digits=2)
        pct_chg = clean_float(rec.pct_chg, allow_negative=True, round_digits=2)
        total_mv = clean_float(rec.total_mv, allow_negative=False, allow_zero=False, round_digits=2)
        pe_ttm = clean_float(rec.pe_ttm, allow_negative=False, allow_zero=False, round_digits=2)
        pb = clean_float(rec.pb, allow_negative=False, allow_zero=False, round_digits=2)
        turnover_rate = clean_float(rec.turnover_rate, allow_negative=False, allow_zero=True, round_digits=2)
        amount = clean_float(rec.amount, allow_negative=False, allow_zero=True, round_digits=2)
        circ_mv = clean_float(rec.circ_mv, allow_negative=False, allow_zero=False, round_digits=2)
        main_net_inflow = clean_float(rec.main_net_inflow, allow_negative=True, allow_zero=True, round_digits=2)

        existing = db.scalar(
            select(MarketSnapshot).where(
                MarketSnapshot.entity_id == ent.id,
                MarketSnapshot.trade_date == rec.trade_date,
            )
        )
        if existing is not None:
            existing.close_price = close_price
            existing.pct_chg = pct_chg
            if total_mv is not None:
                existing.total_mv = total_mv
            if pe_ttm is not None or rec.data_source != "akshare_sina":
                existing.pe_ttm = pe_ttm
            if pb is not None or rec.data_source != "akshare_sina":
                existing.pb = pb
            if turnover_rate is not None:
                existing.turnover_rate = turnover_rate
            if amount is not None:
                existing.amount = amount
            if circ_mv is not None:
                existing.circ_mv = circ_mv
            if main_net_inflow is not None:
                existing.main_net_inflow = main_net_inflow
            existing.provider_timestamp = rec.provider_timestamp
            existing.is_stale = bool(rec.is_stale)
            existing.fallback_from = rec.fallback_from
            existing.data_source = rec.data_source
            existing.updated_at = _utcnow()
        else:
            db.add(
                MarketSnapshot(
                    entity_id=ent.id,
                    trade_date=rec.trade_date,
                    close_price=close_price,
                    pct_chg=pct_chg,
                    total_mv=total_mv,
                    pe_ttm=pe_ttm,
                    pb=pb,
                    turnover_rate=turnover_rate,
                    amount=amount,
                    circ_mv=circ_mv,
                    main_net_inflow=main_net_inflow,
                    provider_timestamp=rec.provider_timestamp,
                    is_stale=bool(rec.is_stale),
                    fallback_from=rec.fallback_from,
                    data_source=rec.data_source,
                )
            )
        success_count += 1
        if idx == total_count or idx % 5 == 0:
            _safe_progress(progress_callback, idx, total_count, success_count, ent.name, provider_label)

    if total_count == 0:
        status = "SUCCESS"
        message = "未找到可同步的 A 股标的"
    elif success_count == total_count:
        status = "SUCCESS"
        message = f"成功同步 {success_count}/{total_count} 家 A 股行情与估值"
        if provider_errors:
            message += _summarize_fallback_toast(failed_provider_names, provider_errors, used_providers)
    elif success_count > 0:
        status = "PARTIAL"
        message = f"部分同步完成：{success_count}/{total_count} 成功，{len(failed_items)} 家待重试"
    else:
        status = "FAILED"
        detail = "; ".join(provider_errors[:2]) if provider_errors else "无可用行情数据"
        message = f"全部行情源同步失败，已保留历史快照（{detail[:160]}）"

    log = SyncLog(
        sync_type="MARKET",
        status=status,
        total_count=total_count,
        success_count=success_count,
        failed_items_json=json.dumps(failed_items, ensure_ascii=False),
        provider_used=provider_label,
        started_at=started_at,
        finished_at=_utcnow(),
        message=message,
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return _to_sync_log_out(log)


def _fetch_stock_financials_with_fallback(
    stock_code: str,
    providers: Sequence[FinancialDataProvider],
    *,
    max_retries: int,
    retry_backoff_base: float,
) -> tuple[list[FinancialReportRecord], str | None, str | None]:
    last_err: str | None = None
    for provider in providers:
        for attempt in range(max_retries + 1):
            try:
                records = provider.fetch_financials(stock_code)
                if records:
                    return records, provider.name, None
                last_err = f"{provider.name}: empty result"
                break
            except Exception as exc:
                last_err = f"{provider.name}: {type(exc).__name__}({exc})"
                logger.warning(
                    "Financial fetch attempt %d failed for %s via %s: %s",
                    attempt + 1,
                    stock_code,
                    provider.name,
                    exc,
                )
                if attempt < max_retries and retry_backoff_base > 0:
                    time.sleep(retry_backoff_base * (2**attempt))
    return [], None, last_err


def sync_financial_reports(
    db: Session,
    *,
    theme_slug: str | None = None,
    stock_codes: Sequence[str] | None = None,
    providers: Sequence[FinancialDataProvider] | None = None,
    delay_seconds: float | None = None,
    max_retries: int = 1,
    progress_callback: ProgressCallback | None = None,
) -> SyncLogOut:
    """Sync latest 4 quarterly + 3 annual reports per stock with isolation and manual_override lock."""
    if not _FINANCIALS_SYNC_LOCK.acquire(blocking=False):
        raise SyncInProgressError("财报同步正在进行中，请等待本次任务完成后再试")
    try:
        return _sync_financial_reports_impl(
            db,
            theme_slug=theme_slug,
            stock_codes=stock_codes,
            providers=providers,
            delay_seconds=delay_seconds,
            max_retries=max_retries,
            progress_callback=progress_callback,
        )
    finally:
        _FINANCIALS_SYNC_LOCK.release()


def _sync_financial_reports_impl(
    db: Session,
    *,
    theme_slug: str | None = None,
    stock_codes: Sequence[str] | None = None,
    providers: Sequence[FinancialDataProvider] | None = None,
    delay_seconds: float | None = None,
    max_retries: int = 1,
    progress_callback: ProgressCallback | None = None,
) -> SyncLogOut:
    started_at = _utcnow()
    entities = _resolve_target_a_shares(db, theme_slug=theme_slug, stock_codes=stock_codes)
    total_count = len(entities)
    provider_list = list(providers) if providers is not None else default_financial_providers()
    effective_delay = financial_sync_delay_seconds() if delay_seconds is None else max(0.0, delay_seconds)
    retry_backoff_base = 0.4 if effective_delay > 0 else 0.0

    success_count = 0
    locked_skipped_count = 0
    failed_items: list[str] = []
    used_providers: list[str] = []
    errors_preview: list[str] = []

    _safe_progress(progress_callback, 0, total_count, 0, "准备同步财报...", "")

    for idx, ent in enumerate(entities):
        code = ent.stock_code
        if not code:
            continue

        if idx > 0 and effective_delay > 0:
            time.sleep(effective_delay)

        _safe_progress(
            progress_callback,
            idx,
            total_count,
            success_count,
            f"{ent.name} ({code})",
            ",".join(used_providers),
        )

        records, used_provider, err = _fetch_stock_financials_with_fallback(
            code,
            provider_list,
            max_retries=max_retries,
            retry_backoff_base=retry_backoff_base,
        )
        if not records or used_provider is None:
            failed_items.append(code)
            if err and len(errors_preview) < 3:
                errors_preview.append(f"{code}: {err[:80]}")
            _safe_progress(
                progress_callback,
                idx + 1,
                total_count,
                success_count,
                f"{ent.name}（失败）",
                ",".join(used_providers),
            )
            continue

        if used_provider not in used_providers:
            used_providers.append(used_provider)

        for rec in records:
            existing = db.scalar(
                select(FinancialReport).where(
                    FinancialReport.entity_id == ent.id,
                    FinancialReport.report_period == rec.report_period,
                    FinancialReport.period_type == rec.period_type,
                )
            )
            # Hard guardrail: NEVER overwrite manually locked financial records
            if existing is not None and existing.manual_override:
                locked_skipped_count += 1
                continue

            sanitized = dict(
                revenue=clean_float(rec.revenue, allow_negative=False, round_digits=2),
                revenue_yoy=clean_float(rec.revenue_yoy, allow_negative=True, round_digits=2),
                net_profit=clean_float(rec.net_profit, allow_negative=True, round_digits=2),
                net_profit_yoy=clean_float(rec.net_profit_yoy, allow_negative=True, round_digits=2),
                gross_margin=clean_float(rec.gross_margin, allow_negative=True, round_digits=2),
                net_margin=clean_float(rec.net_margin, allow_negative=True, round_digits=2),
                rd_ratio=clean_float(rec.rd_ratio, allow_negative=False, round_digits=2),
                roe=clean_float(rec.roe, allow_negative=True, round_digits=2),
            )

            if existing is not None:
                for field, value in sanitized.items():
                    setattr(existing, field, value)
                existing.data_source = rec.data_source
                existing.updated_at = _utcnow()
            else:
                db.add(
                    FinancialReport(
                        entity_id=ent.id,
                        report_period=rec.report_period,
                        period_type=rec.period_type,
                        manual_override=False,
                        data_source=rec.data_source,
                        **sanitized,
                    )
                )

        db.commit()
        success_count += 1
        _safe_progress(
            progress_callback,
            idx + 1,
            total_count,
            success_count,
            f"{ent.name} ({code})",
            ",".join(used_providers),
        )

    if total_count == 0:
        status = "SUCCESS"
        message = "未找到可同步财报的 A 股标的"
    elif success_count == total_count:
        status = "SUCCESS"
        message = f"成功同步 {success_count}/{total_count} 家 A 股近 4 季及近 3 年财报"
    elif success_count > 0:
        status = "PARTIAL"
        message = f"部分财报同步完成：{success_count}/{total_count} 成功，{len(failed_items)} 家失败"
    else:
        status = "FAILED"
        detail = "; ".join(errors_preview) if errors_preview else "财报源无返回"
        message = f"财报同步失败，已保留历史快照（{detail[:160]}）"

    if locked_skipped_count > 0:
        message += f"（已跳过 {locked_skipped_count} 条人工锁定记录）"

    log = SyncLog(
        sync_type="FINANCIALS",
        status=status,
        total_count=total_count,
        success_count=success_count,
        failed_items_json=json.dumps(failed_items, ensure_ascii=False),
        provider_used=",".join(used_providers) if used_providers else "none",
        started_at=started_at,
        finished_at=_utcnow(),
        message=message,
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return _to_sync_log_out(log)


def get_latest_sync_status(db: Session) -> SyncStatusOut:
    def _latest(sync_type: str) -> SyncLogOut | None:
        log = db.scalar(
            select(SyncLog).where(SyncLog.sync_type == sync_type).order_by(SyncLog.id.desc()).limit(1)
        )
        return _to_sync_log_out(log) if log is not None else None

    return SyncStatusOut(market=_latest("MARKET"), financials=_latest("FINANCIALS"))
