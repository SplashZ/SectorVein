"""M9 Investment Thesis Tracking & Fixed-Horizon (1M / 3M / 6M) Post-Hoc Review Service.

Strict anti-lookahead discipline:
- Horizon target dates are opened_date + 30d / 90d / 180d.
- A horizon is ONLY evaluated when target_date <= as_of_date (CST today).
- Close price lookup strictly requires trade_date <= target_date (looking back across non-trading days,
  never using a price from a date after target_date).
- If all historical providers fail and no local snapshot matches <= target_date, status stays UNAVAILABLE
  with null returns (NEVER fabricated 0.0%).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP, localcontext
import json
import logging
from typing import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Entity, InvestmentThesis, MarketSnapshot, Theme
from ..schemas import ThesisCreateIn, ThesisHorizonReviewOut, ThesisOut, ThesisUpdateIn
from .data_providers import clean_float, stock_code_to_em_secid, stock_code_to_market_prefix
from .http_client import throttled_get_json

logger = logging.getLogger(__name__)

_CST = timezone(timedelta(hours=8))
_HORIZON_DAYS: tuple[tuple[str, int], ...] = (
    ("1M", 30),
    ("3M", 90),
    ("6M", 180),
)
_LOOKBACK_CALENDAR_DAYS = 20

_EM_KLINE_URL = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
_TENCENT_KLINE_URL = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"

# Type signature for pluggable historical close fetcher (for offline deterministic tests)
# Args: (symbol_code, target_date_iso, is_index) -> (actual_trade_date_iso, close_price) | None
CloseFetcher = Callable[[str, str, bool], tuple[str, float] | None]


def _today_cst() -> date:
    return datetime.now(_CST).date()


def _parse_iso_date(raw: str | None) -> date:
    if not raw or not raw.strip():
        return _today_cst()
    try:
        return date.fromisoformat(raw.strip()[:10])
    except ValueError as exc:
        raise ValueError(f"日期格式错误（需 YYYY-MM-DD）：{raw}") from exc


def _to_em_secid(code: str, is_index: bool = False) -> str:
    cleaned = code.strip()
    if is_index:
        # 000300 (沪深300), 000001 (上证指数), 000905 (中证500) are Shanghai indices (market=1)
        if cleaned.startswith("399"):
            return f"0.{cleaned}"
        return f"1.{cleaned}"
    return stock_code_to_em_secid(cleaned)


def _to_tencent_symbol(code: str, is_index: bool = False) -> str:
    cleaned = code.strip()
    if is_index:
        return f"sz{cleaned}" if cleaned.startswith("399") else f"sh{cleaned}"
    return f"{stock_code_to_market_prefix(cleaned)}{cleaned}"


def _fetch_close_from_eastmoney(code: str, target_date_iso: str, is_index: bool) -> tuple[str, float] | None:
    target_d = date.fromisoformat(target_date_iso)
    beg = (target_d - timedelta(days=_LOOKBACK_CALENDAR_DAYS)).strftime("%Y%m%d")
    end = target_d.strftime("%Y%m%d")
    payload = throttled_get_json(
        _EM_KLINE_URL,
        host_key="eastmoney_push2",
        operation="em_kline_close",
        params={
            "secid": _to_em_secid(code, is_index=is_index),
            "fields1": "f1,f2,f3",
            "fields2": "f51,f53",
            "klt": "101",
            "fqt": "1",
            "beg": beg,
            "end": end,
        },
        timeout=(4.0, 8.0),
    )
    klines = ((payload.get("data") or {}).get("klines") or []) if isinstance(payload, dict) else []
    best: tuple[str, float] | None = None
    for line in klines:
        parts = str(line).split(",")
        if len(parts) < 2:
            continue
        bar_date = parts[0].strip()[:10]
        if bar_date > target_date_iso:
            continue  # Strict anti-lookahead guard
        close_v = clean_float(parts[1], allow_negative=False, allow_zero=False, round_digits=4)
        if close_v is not None and (best is None or bar_date >= best[0]):
            best = (bar_date, close_v)
    return best


def _fetch_close_from_tencent(code: str, target_date_iso: str, is_index: bool) -> tuple[str, float] | None:
    target_d = date.fromisoformat(target_date_iso)
    beg_iso = (target_d - timedelta(days=_LOOKBACK_CALENDAR_DAYS)).isoformat()
    sym = _to_tencent_symbol(code, is_index=is_index)
    payload = throttled_get_json(
        _TENCENT_KLINE_URL,
        host_key="tencent_qt",
        operation="tencent_kline_close",
        params={"param": f"{sym},day,{beg_iso},{target_date_iso},30,qfq"},
        timeout=(4.0, 8.0),
    )
    node = ((payload.get("data") or {}).get(sym) or {}) if isinstance(payload, dict) else {}
    bars = node.get("qfqday") or node.get("day") or []
    best: tuple[str, float] | None = None
    for row in bars:
        if not isinstance(row, list) or len(row) < 3:
            continue
        bar_date = str(row[0]).strip()[:10]
        if bar_date > target_date_iso:
            continue  # Strict anti-lookahead guard
        close_v = clean_float(row[2], allow_negative=False, allow_zero=False, round_digits=4)
        if close_v is not None and (best is None or bar_date >= best[0]):
            best = (bar_date, close_v)
    return best


def fetch_historical_close_le(
    db: Session,
    code: str,
    target_date_iso: str,
    *,
    is_index: bool = False,
    entity_id: int | None = None,
    custom_fetcher: CloseFetcher | None = None,
) -> tuple[str, float] | None:
    """Resolve the latest trading-day close strictly <= target_date_iso with multi-source fallback."""
    if custom_fetcher is not None:
        res = custom_fetcher(code, target_date_iso, is_index)
        if res is not None:
            bar_date, price = res
            # Enforce anti-lookahead even on custom fetchers
            if bar_date <= target_date_iso and price is not None and price > 0:
                return (bar_date, round(float(price), 4))
        return None

    for fn in (_fetch_close_from_eastmoney, _fetch_close_from_tencent):
        try:
            res = fn(code, target_date_iso, is_index)
            if res is not None:
                return res
        except Exception as exc:  # noqa: BLE001
            logger.debug("Historical close fetch (%s) skipped for %s@%s: %s", fn.__name__, code, target_date_iso, exc)

    # Local MarketSnapshot fallback (strictly <= target_date_iso, within lookback window)
    if not is_index and entity_id is not None:
        min_date = (date.fromisoformat(target_date_iso) - timedelta(days=_LOOKBACK_CALENDAR_DAYS)).isoformat()
        snap = db.scalar(
            select(MarketSnapshot)
            .where(
                MarketSnapshot.entity_id == entity_id,
                MarketSnapshot.trade_date <= target_date_iso,
                MarketSnapshot.trade_date >= min_date,
                MarketSnapshot.close_price.is_not(None),
            )
            .order_by(MarketSnapshot.trade_date.desc())
            .limit(1)
        )
        if snap and snap.close_price is not None and snap.close_price > 0:
            return (snap.trade_date, round(float(snap.close_price), 4))

    return None


def _compute_return_pct(entry: float | None, exit_price: float | None) -> float | None:
    if entry is None or exit_price is None or entry <= 0 or exit_price <= 0:
        return None
    with localcontext() as ctx:
        ctx.prec = 28
        e0 = Decimal(str(entry))
        e1 = Decimal(str(exit_price))
        ret = (e1 - e0) / e0 * Decimal(100)
        return float(ret.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _build_initial_reviews(opened_d: date) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for horizon, days in _HORIZON_DAYS:
        target_d = (opened_d + timedelta(days=days)).isoformat()
        out[horizon] = {
            "horizon": horizon,
            "target_date": target_d,
            "review_date": None,
            "status": "PENDING",
            "stock_close": None,
            "stock_return_pct": None,
            "benchmark_close": None,
            "benchmark_return_pct": None,
            "excess_return_pct": None,
            "note": f"未到期，将于 {target_d} 后可复盘",
        }
    return out


def _parse_reviews_dict(raw: str | None, opened_date_iso: str) -> dict[str, dict]:
    opened_d = _parse_iso_date(opened_date_iso)
    base = _build_initial_reviews(opened_d)
    if not raw:
        return base
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            for horizon, _days in _HORIZON_DAYS:
                if isinstance(parsed.get(horizon), dict):
                    base[horizon].update(parsed[horizon])
    except json.JSONDecodeError:
        pass
    return base


def thesis_to_out(thesis: InvestmentThesis, entity: Entity | None = None) -> ThesisOut:
    reviews_dict = _parse_reviews_dict(thesis.reviews_json, thesis.opened_date)
    reviews_list = [
        ThesisHorizonReviewOut(**reviews_dict[h])
        for h, _ in _HORIZON_DAYS
    ]
    return ThesisOut(
        id=thesis.id,
        theme_id=thesis.theme_id,
        entity_id=thesis.entity_id,
        stock_code=entity.stock_code if entity else None,
        entity_name=entity.name if entity else "",
        title=thesis.title,
        core_thesis=thesis.core_thesis,
        invalidation_criteria=thesis.invalidation_criteria,
        opened_date=thesis.opened_date,
        entry_price=thesis.entry_price,
        benchmark_code=thesis.benchmark_code,
        benchmark_entry_price=thesis.benchmark_entry_price,
        status=thesis.status,  # type: ignore[arg-type]
        reviews=reviews_list,
        closing_note=thesis.closing_note,
        created_at=thesis.created_at,
        updated_at=thesis.updated_at,
    )


def create_thesis(
    db: Session,
    theme: Theme,
    entity: Entity,
    payload: ThesisCreateIn,
    *,
    close_fetcher: CloseFetcher | None = None,
    as_of: date | None = None,
) -> ThesisOut:
    today = as_of or _today_cst()
    opened_d = _parse_iso_date(payload.opened_date) if payload.opened_date else today
    if opened_d > today:
        raise ValueError(f"开仓日期 {opened_d.isoformat()} 不能晚于今日 {today.isoformat()}")
    opened_iso = opened_d.isoformat()

    entry_price = clean_float(payload.entry_price, allow_negative=False, allow_zero=False, round_digits=4)
    if entry_price is None and entity.stock_code:
        fetched = fetch_historical_close_le(
            db,
            entity.stock_code,
            opened_iso,
            is_index=False,
            entity_id=entity.id,
            custom_fetcher=close_fetcher,
        )
        if fetched is not None:
            entry_price = fetched[1]

    bench_code = (payload.benchmark_code or "000300").strip() or "000300"
    bench_entry: float | None = None
    bench_fetched = fetch_historical_close_le(
        db,
        bench_code,
        opened_iso,
        is_index=True,
        custom_fetcher=close_fetcher,
    )
    if bench_fetched is not None:
        bench_entry = bench_fetched[1]

    reviews = _build_initial_reviews(opened_d)
    thesis = InvestmentThesis(
        theme_id=theme.id,
        entity_id=entity.id,
        title=payload.title.strip(),
        core_thesis=payload.core_thesis.strip(),
        invalidation_criteria=payload.invalidation_criteria.strip(),
        opened_date=opened_iso,
        entry_price=entry_price,
        benchmark_code=bench_code,
        benchmark_entry_price=bench_entry,
        status="ACTIVE",
        reviews_json=json.dumps(reviews, ensure_ascii=False),
        closing_note="",
    )
    db.add(thesis)
    db.commit()
    db.refresh(thesis)
    return thesis_to_out(thesis, entity)


def evaluate_thesis_reviews(
    db: Session,
    thesis: InvestmentThesis,
    entity: Entity,
    *,
    close_fetcher: CloseFetcher | None = None,
    as_of: date | None = None,
) -> ThesisOut:
    """Evaluate all matured 1M/3M/6M horizons strictly using trading closes <= target_date."""
    today = as_of or _today_cst()
    today_iso = today.isoformat()
    reviews = _parse_reviews_dict(thesis.reviews_json, thesis.opened_date)

    # Backfill missing entry/benchmark prices if previously unavailable
    if thesis.entry_price is None and entity.stock_code:
        fetched = fetch_historical_close_le(
            db,
            entity.stock_code,
            thesis.opened_date,
            is_index=False,
            entity_id=entity.id,
            custom_fetcher=close_fetcher,
        )
        if fetched is not None:
            thesis.entry_price = fetched[1]

    if thesis.benchmark_entry_price is None:
        bench_fetched = fetch_historical_close_le(
            db,
            thesis.benchmark_code,
            thesis.opened_date,
            is_index=True,
            custom_fetcher=close_fetcher,
        )
        if bench_fetched is not None:
            thesis.benchmark_entry_price = bench_fetched[1]

    for horizon, _days in _HORIZON_DAYS:
        slot = reviews[horizon]
        target_iso = str(slot["target_date"])
        if target_iso > today_iso:
            slot["status"] = "PENDING"
            slot["note"] = f"未到期，将于 {target_iso} 后可复盘"
            continue

        # Already completed with concrete return -> keep immutable snapshot
        if slot.get("status") == "COMPLETED" and slot.get("stock_return_pct") is not None:
            continue

        if not entity.stock_code or thesis.entry_price is None:
            slot["status"] = "UNAVAILABLE"
            slot["stock_return_pct"] = None
            slot["excess_return_pct"] = None
            slot["note"] = "缺少入场价或A股代码，暂无法复盘（绝不补假 0%）"
            continue

        stock_bar = fetch_historical_close_le(
            db,
            entity.stock_code,
            target_iso,
            is_index=False,
            entity_id=entity.id,
            custom_fetcher=close_fetcher,
        )
        if stock_bar is None:
            slot["status"] = "UNAVAILABLE"
            slot["review_date"] = None
            slot["stock_close"] = None
            slot["stock_return_pct"] = None
            slot["benchmark_close"] = None
            slot["benchmark_return_pct"] = None
            slot["excess_return_pct"] = None
            slot["note"] = "历史行情源暂不可用，保持待复盘（未写入假数据）"
            continue

        review_date, stock_close = stock_bar
        stock_ret = _compute_return_pct(thesis.entry_price, stock_close)

        bench_close: float | None = None
        bench_ret: float | None = None
        excess_ret: float | None = None
        if thesis.benchmark_entry_price is not None:
            bench_bar = fetch_historical_close_le(
                db,
                thesis.benchmark_code,
                target_iso,
                is_index=True,
                custom_fetcher=close_fetcher,
            )
            if bench_bar is not None:
                bench_close = bench_bar[1]
                bench_ret = _compute_return_pct(thesis.benchmark_entry_price, bench_close)
                if stock_ret is not None and bench_ret is not None:
                    with localcontext() as ctx:
                        ctx.prec = 28
                        diff = Decimal(str(stock_ret)) - Decimal(str(bench_ret))
                        excess_ret = float(diff.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

        slot["status"] = "COMPLETED"
        slot["review_date"] = review_date
        slot["stock_close"] = round(stock_close, 2)
        slot["stock_return_pct"] = stock_ret
        slot["benchmark_close"] = round(bench_close, 2) if bench_close is not None else None
        slot["benchmark_return_pct"] = bench_ret
        slot["excess_return_pct"] = excess_ret
        slot["note"] = (
            f"取 {review_date} 收盘价复盘"
            if review_date == target_iso
            else f"{target_iso} 非交易日，回溯至最近交易日 {review_date} 收盘价"
        )

    thesis.reviews_json = json.dumps(reviews, ensure_ascii=False)
    thesis.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(thesis)
    return thesis_to_out(thesis, entity)


def update_thesis(db: Session, thesis: InvestmentThesis, entity: Entity, payload: ThesisUpdateIn) -> ThesisOut:
    if payload.status is not None:
        thesis.status = payload.status
    if payload.invalidation_criteria is not None:
        thesis.invalidation_criteria = payload.invalidation_criteria.strip()
    if payload.closing_note is not None:
        thesis.closing_note = payload.closing_note.strip()
    thesis.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(thesis)
    return thesis_to_out(thesis, entity)
