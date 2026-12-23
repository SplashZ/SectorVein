"""M9 Institutional A-Share Segment Comps & Canvas Heatmap Metrics Service.

Uses 28-digit Decimal arithmetic for peer statistics (P25 / Median / P75 / Mean / Min / Max),
strictly excludes negative denominators (e.g. negative/zero PE or PB) while explicitly
reporting every excluded peer, flags low-sample metrics (<3 valid peers), and lists omitted metrics.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
import json
import math
from typing import Any, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import EntityIntelCache, FinancialReport, MarketSnapshot, Theme, ThemeEntity
from ..schemas import (
    CompsExcludedPeerOut,
    CompsMetricSummaryOut,
    CompsPeerRowOut,
    ThemeCompsOut,
)

_METRIC_SPECS: tuple[tuple[str, str, str, bool], ...] = (
    ("total_mv", "总市值", "亿", True),
    ("pct_chg", "涨跌幅", "%", False),
    ("pe_ttm", "PE (TTM)", "x", True),
    ("pb", "市净率 PB", "x", True),
    ("turnover_rate", "换手率", "%", False),
    ("revenue_yoy", "营收同比", "%", False),
    ("net_profit_yoy", "净利同比", "%", False),
    ("gross_margin", "毛利率", "%", False),
    ("roe", "ROE", "%", False),
    ("rd_ratio", "研发率", "%", False),
)

_STATUS_PURITY_BASE = {
    "CORE_LEADER": 54,
    "KEY_PLAYER": 38,
    "ELASTIC": 22,
}
_RELATION_PURITY_BONUS = {
    "CORE": 30,
    "DIRECT": 26,
    "INDIRECT": 14,
    "EQUITY": 10,
}
_CREDIBILITY_PURITY_BONUS = {
    "CONFIRMED": 16,
    "HIGH": 10,
    "UNVERIFIED": 2,
}


def _to_decimal(val: float | int | None) -> Decimal | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
        return None
    try:
        return Decimal(str(val))
    except (InvalidOperation, ValueError):
        return None


def _round_dec(val: Decimal, places: int = 2) -> float:
    quant = Decimal("1") if places <= 0 else Decimal("1." + "0" * places)
    return float(val.quantize(quant, rounding=ROUND_HALF_UP))


def _decimal_quantile(sorted_vals: list[Decimal], q: Decimal) -> Decimal:
    """Linear-interpolated percentile in 28-digit Decimal precision (inclusive R-7 method)."""
    n = len(sorted_vals)
    if n == 1:
        return sorted_vals[0]
    with localcontext() as ctx:
        ctx.prec = 28
        pos = q * Decimal(n - 1)
        lo = int(pos)
        hi = min(lo + 1, n - 1)
        frac = pos - Decimal(lo)
        return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * frac


def compute_purity_score(
    status_tier: str,
    relation_tier: str,
    credibility: str,
    products_count: int = 0,
    evidences_count: int = 0,
) -> int:
    """Deterministic 0-100 binding purity score for heatmap coloring and peer comparison."""
    score = (
        _STATUS_PURITY_BASE.get(status_tier, 32)
        + _RELATION_PURITY_BONUS.get(relation_tier, 12)
        + _CREDIBILITY_PURITY_BONUS.get(credibility, 8)
    )
    if products_count >= 2:
        score += 3
    elif products_count == 1:
        score += 2
    if evidences_count >= 2:
        score += 2
    elif evidences_count == 1:
        score += 1
    return max(10, min(100, int(score)))


def compute_metric_statistics(values: Sequence[float]) -> dict[str, float | int | None]:
    """Compute min/p25/median/p75/max/mean using 28-digit Decimal precision."""
    decs = [d for v in values if (d := _to_decimal(v)) is not None]
    if not decs:
        return {
            "valid_count": 0,
            "min": None,
            "p25": None,
            "median": None,
            "p75": None,
            "max": None,
            "mean": None,
        }
    decs.sort()
    with localcontext() as ctx:
        ctx.prec = 28
        total = sum(decs, Decimal(0))
        mean_val = total / Decimal(len(decs))
        p25 = _decimal_quantile(decs, Decimal("0.25"))
        med = _decimal_quantile(decs, Decimal("0.50"))
        p75 = _decimal_quantile(decs, Decimal("0.75"))
    return {
        "valid_count": len(decs),
        "min": _round_dec(decs[0], 2),
        "p25": _round_dec(p25, 2),
        "median": _round_dec(med, 2),
        "p75": _round_dec(p75, 2),
        "max": _round_dec(decs[-1], 2),
        "mean": _round_dec(mean_val, 2),
    }


def compute_percentile_rank(value: float, all_valid: Sequence[float]) -> float | None:
    """Return 0-100 percentile rank of value within all_valid (None if <2 valid peers)."""
    target = _to_decimal(value)
    decs = sorted(d for v in all_valid if (d := _to_decimal(v)) is not None)
    if target is None or len(decs) < 2:
        return None
    below = sum(1 for d in decs if d < target)
    equal = sum(1 for d in decs if d == target)
    with localcontext() as ctx:
        ctx.prec = 28
        pct = (Decimal(below) + Decimal("0.5") * Decimal(max(equal - 1, 0))) / Decimal(len(decs) - 1) * Decimal(100)
        pct = max(Decimal(0), min(Decimal(100), pct))
    return _round_dec(pct, 1)


def compute_graph_heatmap_metrics(
    db: Session,
    theme_entities: Sequence[ThemeEntity],
    market_map: dict[int, MarketSnapshot],
) -> dict[int, dict[str, Any]]:
    """Pure SQLite (zero network) heatmap metrics enrichment for /api/themes/{slug}/graph."""
    seg_pe_values: dict[tuple[str, str], list[float]] = {}
    stock_codes: list[str] = []
    for te in theme_entities:
        ent = te.entity
        if ent.entity_type != "A_SHARE":
            continue
        if ent.stock_code:
            stock_codes.append(ent.stock_code)
        snap = market_map.get(ent.id)
        if snap and snap.pe_ttm is not None and snap.pe_ttm > 0:
            key = (te.layer.code, te.sub_segment)
            seg_pe_values.setdefault(key, []).append(float(snap.pe_ttm))

    # Optionally reuse cached disclosures.fund_flow.latest_main_yi (zero network)
    cached_flow_by_code: dict[str, float] = {}
    if stock_codes:
        cache_rows = db.scalars(
            select(EntityIntelCache).where(
                EntityIntelCache.stock_code.in_(stock_codes),
                EntityIntelCache.intel_type == "disclosures",
            )
        ).all()
        for row in cache_rows:
            try:
                parsed = json.loads(row.payload_json or "{}")
                ff = parsed.get("fund_flow") if isinstance(parsed, dict) else None
                val = ff.get("latest_main_yi") if isinstance(ff, dict) else None
                if isinstance(val, (int, float)) and not math.isnan(val) and not math.isinf(val):
                    cached_flow_by_code[row.stock_code] = round(float(val), 2)
            except (json.JSONDecodeError, TypeError, ValueError):
                continue

    result: dict[int, dict[str, Any]] = {}
    for te in theme_entities:
        ent = te.entity
        snap = market_map.get(ent.id)
        pe_pct: float | None = None
        if ent.entity_type == "A_SHARE" and snap and snap.pe_ttm is not None and snap.pe_ttm > 0:
            peers_pe = seg_pe_values.get((te.layer.code, te.sub_segment), [])
            pe_pct = compute_percentile_rank(float(snap.pe_ttm), peers_pe)

        flow_val: float | None = None
        if snap and snap.main_net_inflow is not None:
            flow_val = round(float(snap.main_net_inflow), 2)
        elif ent.stock_code and ent.stock_code in cached_flow_by_code:
            flow_val = cached_flow_by_code[ent.stock_code]

        purity = compute_purity_score(
            te.status_tier,
            te.relation_tier,
            te.credibility,
            products_count=len(te.products),
            evidences_count=len(te.evidences),
        )
        result[ent.id] = {
            "pe_percentile_in_segment": pe_pct,
            "purity_score": purity,
            "main_net_inflow_latest": flow_val,
        }
    return result


def _latest_financial_by_entity(db: Session, entity_ids: Sequence[int]) -> dict[int, FinancialReport]:
    """Select the freshest available financial report (prefer latest QUARTER, fallback ANNUAL)."""
    if not entity_ids:
        return {}
    rows = db.scalars(
        select(FinancialReport)
        .where(FinancialReport.entity_id.in_(entity_ids))
        .order_by(FinancialReport.entity_id, FinancialReport.report_period.desc())
    ).all()
    latest_q: dict[int, FinancialReport] = {}
    latest_a: dict[int, FinancialReport] = {}
    for r in rows:
        if r.period_type == "QUARTER" and r.entity_id not in latest_q:
            latest_q[r.entity_id] = r
        elif r.period_type == "ANNUAL" and r.entity_id not in latest_a:
            latest_a[r.entity_id] = r
    merged: dict[int, FinancialReport] = {}
    for eid in entity_ids:
        merged[eid] = latest_q.get(eid) or latest_a.get(eid)  # type: ignore[assignment]
    return {k: v for k, v in merged.items() if v is not None}


def build_theme_comps(
    db: Session,
    theme: Theme,
    *,
    sub_segment: str | None = None,
    layer_code: str | None = None,
    entity_ids: Sequence[int] | None = None,
) -> ThemeCompsOut:
    """Build institutional A-share Comps table for a theme or sub-segment slice."""
    all_tes = db.scalars(
        select(ThemeEntity)
        .where(ThemeEntity.theme_id == theme.id)
        .options(
            selectinload(ThemeEntity.entity),
            selectinload(ThemeEntity.layer),
            selectinload(ThemeEntity.products),
            selectinload(ThemeEntity.evidences),
        )
        .order_by(ThemeEntity.id.asc())
    ).all()

    a_share_tes = [te for te in all_tes if te.entity.entity_type == "A_SHARE"]
    available_segments = sorted({te.sub_segment for te in a_share_tes if te.sub_segment})

    selected = list(a_share_tes)
    if sub_segment and sub_segment.strip():
        target_seg = sub_segment.strip()
        selected = [te for te in selected if te.sub_segment == target_seg]
    if layer_code and layer_code.strip():
        target_layer = layer_code.strip()
        selected = [te for te in selected if te.layer.code == target_layer]
    if entity_ids:
        id_set = set(entity_ids)
        selected = [te for te in selected if te.entity_id in id_set]

    sel_ids = [te.entity_id for te in selected]
    market_rows = (
        db.scalars(
            select(MarketSnapshot)
            .where(MarketSnapshot.entity_id.in_(sel_ids))
            .order_by(MarketSnapshot.entity_id, MarketSnapshot.trade_date.desc())
        ).all()
        if sel_ids
        else []
    )
    market_map: dict[int, MarketSnapshot] = {}
    for m in market_rows:
        if m.entity_id not in market_map:
            market_map[m.entity_id] = m

    fin_map = _latest_financial_by_entity(db, sel_ids)

    raw_rows: list[dict[str, Any]] = []
    excluded_peers: list[CompsExcludedPeerOut] = []
    metric_buckets: dict[str, list[float]] = {m[0]: [] for m in _METRIC_SPECS}

    for te in selected:
        ent = te.entity
        snap = market_map.get(ent.id)
        fin = fin_map.get(ent.id)
        purity = compute_purity_score(
            te.status_tier,
            te.relation_tier,
            te.credibility,
            products_count=len(te.products),
            evidences_count=len(te.evidences),
        )

        # Clean & check denominator validity for PE and PB
        raw_pe = snap.pe_ttm if snap else None
        raw_pb = snap.pb if snap else None

        valid_pe: float | None = None
        if raw_pe is not None and _to_decimal(raw_pe) is not None and raw_pe > 0:
            valid_pe = round(float(raw_pe), 2)
        else:
            if raw_pe is not None and raw_pe <= 0:
                reason = "负分母（负PE/亏损）已剔除"
            elif fin is not None and fin.net_profit is not None and fin.net_profit <= 0:
                reason = f"当期归母净利润为负（{fin.net_profit:.2f}亿），PE 已剔除负分母"
            else:
                reason = "暂无有效 PE(TTM) 数据，未计入 PE 统计"
            excluded_peers.append(
                CompsExcludedPeerOut(
                    entity_id=ent.id,
                    stock_code=ent.stock_code,
                    name=ent.name,
                    metric="pe_ttm",
                    metric_label="PE (TTM)",
                    raw_value=raw_pe if (raw_pe is not None and not math.isnan(raw_pe)) else None,
                    reason=reason,
                )
            )

        valid_pb: float | None = None
        if raw_pb is not None and _to_decimal(raw_pb) is not None and raw_pb > 0:
            valid_pb = round(float(raw_pb), 2)
        elif raw_pb is not None and raw_pb <= 0:
            excluded_peers.append(
                CompsExcludedPeerOut(
                    entity_id=ent.id,
                    stock_code=ent.stock_code,
                    name=ent.name,
                    metric="pb",
                    metric_label="市净率 PB",
                    raw_value=round(float(raw_pb), 2),
                    reason="净资产为负（负PB）已剔除负分母",
                )
            )

        row_vals: dict[str, float | None] = {
            "total_mv": snap.total_mv if (snap and snap.total_mv is not None and snap.total_mv > 0) else None,
            "pct_chg": snap.pct_chg if snap else None,
            "pe_ttm": valid_pe,
            "pb": valid_pb,
            "turnover_rate": snap.turnover_rate if snap else None,
            "revenue_yoy": fin.revenue_yoy if fin else None,
            "net_profit_yoy": fin.net_profit_yoy if fin else None,
            "gross_margin": fin.gross_margin if fin else None,
            "roe": fin.roe if fin else None,
            "rd_ratio": fin.rd_ratio if fin else None,
        }

        for m_key, _m_label, _m_unit, positive_only in _METRIC_SPECS:
            val = row_vals[m_key]
            if val is not None and _to_decimal(val) is not None:
                if not positive_only or val > 0:
                    metric_buckets[m_key].append(float(val))

        raw_rows.append(
            {
                "entity_id": ent.id,
                "stock_code": ent.stock_code,
                "name": ent.name,
                "industry": ent.industry,
                "layer_code": te.layer.code,
                "sub_segment": te.sub_segment,
                "status_tier": te.status_tier,
                "relation_tier": te.relation_tier,
                "credibility": te.credibility,
                "purity_score": purity,
                "close_price": snap.close_price if snap else None,
                "report_period": fin.report_period if fin else None,
                **row_vals,
            }
        )

    metrics_summary: list[CompsMetricSummaryOut] = []
    summary_by_key: dict[str, CompsMetricSummaryOut] = {}
    low_sample_warnings: list[str] = []
    omitted_metrics: list[str] = []

    for m_key, m_label, m_unit, _pos_only in _METRIC_SPECS:
        stats = compute_metric_statistics(metric_buckets[m_key])
        summary_item = CompsMetricSummaryOut(
            metric=m_key,
            label=m_label,
            unit=m_unit,
            **stats,
        )
        metrics_summary.append(summary_item)
        summary_by_key[m_key] = summary_item
        if stats["valid_count"] == 0:
            omitted_metrics.append(f"{m_label}（当前样本全部缺失或为负分母）")
        elif int(stats["valid_count"]) < 3:
            low_sample_warnings.append(
                f"{m_label} 有效样本仅 {stats['valid_count']} 家（< 3 家），中位数与分位仅供参考"
            )

    pe_median = _to_decimal(summary_by_key["pe_ttm"].median)
    pb_median = _to_decimal(summary_by_key["pb"].median)
    pe_valid_list = metric_buckets["pe_ttm"]

    peers_out: list[CompsPeerRowOut] = []
    for row in raw_rows:
        pe_vs_med: float | None = None
        pe_pct: float | None = None
        if row["pe_ttm"] is not None and pe_median is not None and pe_median > 0:
            with localcontext() as ctx:
                ctx.prec = 28
                pe_d = _to_decimal(row["pe_ttm"])
                if pe_d is not None:
                    pe_vs_med = _round_dec((pe_d - pe_median) / pe_median * Decimal(100), 1)
            pe_pct = compute_percentile_rank(row["pe_ttm"], pe_valid_list)

        pb_vs_med: float | None = None
        if row["pb"] is not None and pb_median is not None and pb_median > 0:
            with localcontext() as ctx:
                ctx.prec = 28
                pb_d = _to_decimal(row["pb"])
                if pb_d is not None:
                    pb_vs_med = _round_dec((pb_d - pb_median) / pb_median * Decimal(100), 1)

        peers_out.append(
            CompsPeerRowOut(
                **row,
                pe_vs_median_pct=pe_vs_med,
                pe_percentile=pe_pct,
                pb_vs_median_pct=pb_vs_med,
            )
        )

    # Sort peers by status tier, then descending total_mv
    tier_order = {"CORE_LEADER": 0, "KEY_PLAYER": 1, "ELASTIC": 2}
    peers_out.sort(
        key=lambda r: (
            tier_order.get(r.status_tier, 9),
            -(r.total_mv or -1.0),
            r.entity_id,
        )
    )

    if sub_segment and sub_segment.strip():
        slice_label = f"{theme.name} · {sub_segment.strip()}"
    elif layer_code and layer_code.strip():
        layer_names = {"upstream": "上游", "midstream": "中游", "downstream": "下游"}
        slice_label = f"{theme.name} · {layer_names.get(layer_code.strip(), layer_code.strip())}"
    else:
        slice_label = f"{theme.name} · 全链 A 股"

    return ThemeCompsOut(
        theme_slug=theme.slug,
        theme_name=theme.name,
        slice_label=slice_label,
        sub_segment=sub_segment.strip() if sub_segment and sub_segment.strip() else None,
        layer_code=layer_code.strip() if layer_code and layer_code.strip() else None,
        available_segments=available_segments,
        peer_count=len(peers_out),
        metrics_summary=metrics_summary,
        peers=peers_out,
        excluded_peers=excluded_peers,
        low_sample_warnings=low_sample_warnings,
        omitted_metrics=omitted_metrics,
        generated_at=datetime.now(timezone.utc),
    )
