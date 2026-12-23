"""M10 Anti-Hallucination Financial & Qualitative Report Audit Service.

Enforces three deterministic guardrails with 28-digit Decimal precision:
1. Numeric Rigor (1% tolerance): extracts Chinese financial numbers (亿/万亿/倍/%/元,
   including accounting parentheses negatives like `(2.5亿)`) from prose or Markdown
   tables and cross-checks them against authoritative SQLite MarketSnapshot & FinancialReport rows.
2. Placeholder Blacklist: blocks TODO / TBD / 待补充 / 暂无 / 示例 stub content.
3. Unverified Market-Share Yellow Flag: flags exact percentage market-share claims lacking
   an accompanying official announcement/report/partner evidence source.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
import math
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Entity, FinancialReport, MarketSnapshot
from ..schemas import AiExtractedDraftOut, AuditFindingOut, ReportAuditOut

AUDIT_TOLERANCE_PCT = Decimal("1.0")

# Aligned with scripts/validate_seed.py anti-stub blacklist
_FORBIDDEN_PLACEHOLDER_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)\b(todo|tbd|fixme|lorem\s+ipsum|placeholder)\b"),
    re.compile(r"^(暂无|暂无数据|待补充|待定|待完善|示例|示例数据|测试数据|无|N/A|NA|-+)$", re.IGNORECASE),
    re.compile(r"(示例产品|示例壁垒|示例公司|待补充数据|敬请期待)"),
)

# Chinese financial number token (handles optional sign, accounting parens, commas, units)
_NUM_EXPR = r"(?P<paren_open>[（(])?\s*(?P<sign>[+-])?\s*(?P<num>\d+(?:,\d{3})*(?:\.\d+)?)\s*(?P<unit>万亿元|万亿|亿元|亿|万元|万|倍|x|X|%|元)?\s*(?P<paren_close>[）)])?"

# Metric regexes: (metric_key, display_label, expected_unit_kind, pattern)
# unit_kind: "yi" (亿元), "multiple" (x/倍), "pct" (%), "yuan" (元)
_CONN = r"(?:高达|低至|仅为|约为|约合|达到|实现|超过|接近|仅|约|为|达|超|近|[:：|])?\s*"
_METRIC_PATTERNS: tuple[tuple[str, str, str, re.Pattern[str]], ...] = (
    (
        "total_mv",
        "总市值",
        "yi",
        re.compile(r"(?:总市值|市值)\s*" + _CONN + _NUM_EXPR),
    ),
    (
        "pe_ttm",
        "PE (TTM)",
        "multiple",
        re.compile(r"(?:PE\s*\(?TTM\)?|动态市盈率|市盈率)\s*" + _CONN + _NUM_EXPR, re.IGNORECASE),
    ),
    (
        "pb",
        "市净率 PB",
        "multiple",
        re.compile(r"(?:市净率\s*(?:PB)?|\bPB\b)\s*" + _CONN + _NUM_EXPR),
    ),
    (
        "close_price",
        "股价",
        "yuan",
        re.compile(r"(?:最新价|收盘价|股价)\s*" + _CONN + r"[¥￥]?\s*" + _NUM_EXPR),
    ),
    (
        "revenue",
        "营业收入",
        "yi",
        re.compile(r"(?:营业收入|营业总收入|营收)(?!同比|增速|占比)\s*" + _CONN + _NUM_EXPR),
    ),
    (
        "net_profit",
        "归母净利润",
        "yi",
        re.compile(r"(?:归母净利润|归属净利润|净利润)(?!同比|增速|率)\s*(?:亏损\s*)?" + _CONN + _NUM_EXPR),
    ),
    (
        "revenue_yoy",
        "营收同比",
        "pct",
        re.compile(r"(?:营收同比|营业收入同比|营收增速)\s*(?:增长|下滑|上升|下降)?\s*" + _CONN + _NUM_EXPR),
    ),
    (
        "net_profit_yoy",
        "净利同比",
        "pct",
        re.compile(r"(?:归母净利润同比|净利润同比|净利同比|净利增速)\s*(?:增长|下滑|上升|下降)?\s*" + _CONN + _NUM_EXPR),
    ),
    (
        "gross_margin",
        "毛利率",
        "pct",
        re.compile(r"(?:销售毛利率|综合毛利率|毛利率)\s*" + _CONN + _NUM_EXPR),
    ),
    (
        "roe",
        "ROE",
        "pct",
        re.compile(r"(?:净资产收益率|ROE)\s*" + _CONN + _NUM_EXPR, re.IGNORECASE),
    ),
)

_EXACT_SHARE_RE = re.compile(r"(?:市占率|市场份额|份额)[^。；\n]{0,14}?(\d+(?:\.\d+)?)\s*%")
_DIRECT_PCT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%")


@dataclass
class ExtractedClaim:
    metric: str
    label: str
    unit_kind: str
    value: Decimal
    raw_text: str


def _parse_number_match(match: re.Match[str], unit_kind: str) -> Decimal | None:
    raw_num = (match.group("num") or "").replace(",", "")
    if not raw_num:
        return None
    try:
        val = Decimal(raw_num)
    except InvalidOperation:
        return None

    sign = match.group("sign") or ""
    p_open = match.group("paren_open")
    p_close = match.group("paren_close")
    is_neg = sign == "-" or bool(p_open and p_close)
    # Also catch explicit Chinese negative word right before number (e.g. "亏损 2.5亿")
    prefix = match.group(0)
    if "亏损" in prefix or "下滑" in prefix:
        is_neg = True

    unit = (match.group("unit") or "").strip()

    with localcontext() as ctx:
        ctx.prec = 28
        if unit_kind == "yi":
            if unit in {"万亿", "万亿元"}:
                val = val * Decimal("10000")
            elif unit in {"万", "万元"}:
                val = val / Decimal("10000")
            elif unit in {"%", "倍", "x", "X"}:
                return None  # Wrong unit for monetary amount
        elif unit_kind == "pct":
            if unit in {"亿", "亿元", "万亿", "万亿元", "万", "万元", "倍", "x", "X"}:
                return None
        elif unit_kind == "multiple":
            if unit in {"%", "亿", "亿元", "万亿", "万亿元", "万", "万元", "元"}:
                return None
        elif unit_kind == "yuan":
            if unit in {"%", "亿", "亿元", "万亿", "万亿元", "倍", "x", "X"}:
                return None

        if is_neg and val > 0:
            val = -val
    return val


def extract_chinese_financial_claims(text: str) -> list[ExtractedClaim]:
    """Extract normalized financial claims (with accounting parentheses negative support)."""
    if not text or not text.strip():
        return []
    claims: list[ExtractedClaim] = []
    seen: set[tuple[str, str]] = set()
    for metric, label, unit_kind, pattern in _METRIC_PATTERNS:
        for m in pattern.finditer(text):
            val = _parse_number_match(m, unit_kind)
            if val is None:
                continue
            key = (metric, str(val.normalize()))
            if key in seen:
                continue
            seen.add(key)
            claims.append(
                ExtractedClaim(
                    metric=metric,
                    label=label,
                    unit_kind=unit_kind,
                    value=val,
                    raw_text=m.group(0).strip(),
                )
            )
    return claims


def _format_val(val: Decimal, unit_kind: str) -> str:
    rounded = val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if unit_kind == "yi":
        return f"{rounded}亿"
    if unit_kind == "pct":
        return f"{rounded}%"
    if unit_kind == "multiple":
        return f"{rounded}x"
    return f"¥{rounded}"


def _to_dec(val: float | None) -> Decimal | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
        return None
    try:
        return Decimal(str(val))
    except (InvalidOperation, ValueError):
        return None


def _build_ground_truth_candidates(
    db: Session,
    entity_id: int,
) -> dict[str, list[tuple[Decimal, str]]]:
    """Gather authoritative DB values per metric across latest MarketSnapshot & recent FinancialReports."""
    truth: dict[str, list[tuple[Decimal, str]]] = {}

    def _push(metric: str, raw: float | None, source_tag: str) -> None:
        d = _to_dec(raw)
        if d is not None:
            truth.setdefault(metric, []).append((d, source_tag))

    snap = db.scalar(
        select(MarketSnapshot)
        .where(MarketSnapshot.entity_id == entity_id)
        .order_by(MarketSnapshot.trade_date.desc())
        .limit(1)
    )
    if snap is not None:
        tag = f"行情 {snap.trade_date}"
        _push("close_price", snap.close_price, tag)
        _push("total_mv", snap.total_mv, tag)
        _push("pe_ttm", snap.pe_ttm, tag)
        _push("pb", snap.pb, tag)

    fins = db.scalars(
        select(FinancialReport)
        .where(FinancialReport.entity_id == entity_id)
        .order_by(FinancialReport.report_period.desc())
        .limit(8)
    ).all()
    for fin in fins:
        tag = f"财报 {fin.report_period}"
        _push("revenue", fin.revenue, tag)
        _push("net_profit", fin.net_profit, tag)
        _push("revenue_yoy", fin.revenue_yoy, tag)
        _push("net_profit_yoy", fin.net_profit_yoy, tag)
        _push("gross_margin", fin.gross_margin, tag)
        _push("roe", fin.roe, tag)

    return truth


def check_placeholders(fields: dict[str, Any]) -> list[AuditFindingOut]:
    findings: list[AuditFindingOut] = []

    def _scan(val: Any, path: str) -> None:
        if isinstance(val, str):
            stripped = val.strip()
            if not stripped:
                return
            for pat in _FORBIDDEN_PLACEHOLDER_PATTERNS:
                if pat.search(stripped):
                    findings.append(
                        AuditFindingOut(
                            level="FAIL",
                            category="PLACEHOLDER",
                            metric=path,
                            claimed_value=stripped[:80],
                            message=f"字段 {path} 含有禁用占位敷衍词：{stripped[:40]!r}",
                        )
                    )
                    return
        elif isinstance(val, list):
            for idx, item in enumerate(val):
                _scan(item, f"{path}[{idx}]")
        elif isinstance(val, dict):
            for k, v in val.items():
                _scan(v, f"{path}.{k}")

    for k, v in fields.items():
        _scan(v, k)
    return findings


def audit_research_payload(
    db: Session,
    entity: Entity,
    *,
    raw_text: str = "",
    draft: AiExtractedDraftOut | None = None,
    tolerance_pct: Decimal = AUDIT_TOLERANCE_PCT,
) -> ReportAuditOut:
    """Audit raw research text and/or AI-extracted draft against SQLite ground truth & zero-hallucination rules."""
    findings: list[AuditFindingOut] = []
    truth = _build_ground_truth_candidates(db, entity.id)

    # 1. Placeholder scan across raw text & structured draft
    scan_payload: dict[str, Any] = {}
    if raw_text.strip():
        scan_payload["text"] = raw_text
    if draft is not None:
        scan_payload["draft"] = draft.model_dump()
    findings.extend(check_placeholders(scan_payload))

    # 2. Gather full text to extract numeric financial claims
    combined_chunks = [raw_text]
    if draft is not None:
        if draft.tech_barrier_md:
            combined_chunks.append(draft.tech_barrier_md)
        if draft.revenue_exposure:
            combined_chunks.append(draft.revenue_exposure)
        for p in draft.products:
            combined_chunks.append(f"{p.product_name} {p.market_share} {p.description}")
        for ev in draft.evidences:
            combined_chunks.append(f"{ev.title} {ev.excerpt}")
    combined_text = "\n".join(c for c in combined_chunks if c and c.strip())

    claims = extract_chinese_financial_claims(combined_text)
    for claim in claims:
        # Consistency check: negative PE is invalid by convention
        if claim.metric == "pe_ttm" and claim.value <= 0:
            findings.append(
                AuditFindingOut(
                    level="FAIL",
                    category="CONSISTENCY",
                    metric=claim.label,
                    claimed_value=_format_val(claim.value, claim.unit_kind),
                    message=f"检测到非正数 PE 宣称（{claim.raw_text}），按投研规范亏损/负 PE 不得作为有效估值展示",
                )
            )
            continue

        candidates = truth.get(claim.metric)
        if not candidates:
            findings.append(
                AuditFindingOut(
                    level="WARN",
                    category="NUMERIC",
                    metric=claim.label,
                    claimed_value=_format_val(claim.value, claim.unit_kind),
                    db_value=None,
                    message=f"{claim.label} 宣称 {_format_val(claim.value, claim.unit_kind)}，但库内尚无权威基准数据可供交叉核验",
                )
            )
            continue

        # Find closest matching authoritative period/snapshot using 28-digit Decimal arithmetic
        best_diff_pct: Decimal | None = None
        best_truth: tuple[Decimal, str] | None = None
        with localcontext() as ctx:
            ctx.prec = 28
            for db_val, src_tag in candidates:
                abs_diff = abs(claim.value - db_val)
                if db_val == 0:
                    diff_pct = Decimal("0") if abs_diff <= Decimal("0.05") else Decimal("100")
                else:
                    diff_pct = (abs_diff / abs(db_val)) * Decimal("100")
                if best_diff_pct is None or diff_pct < best_diff_pct:
                    best_diff_pct = diff_pct
                    best_truth = (db_val, src_tag)

        assert best_diff_pct is not None and best_truth is not None
        db_val, src_tag = best_truth
        diff_float = float(best_diff_pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        claimed_str = _format_val(claim.value, claim.unit_kind)
        db_str = f"{_format_val(db_val, claim.unit_kind)} ({src_tag})"

        # Pass if relative error <= tolerance_pct (1.0%), or rounding within 0.02 absolute units
        if best_diff_pct <= tolerance_pct or abs(claim.value - db_val) <= Decimal("0.02"):
            findings.append(
                AuditFindingOut(
                    level="PASS",
                    category="NUMERIC",
                    metric=claim.label,
                    claimed_value=claimed_str,
                    db_value=db_str,
                    diff_pct=diff_float,
                    message=f"{claim.label} 核验通过（宣称 {claimed_str} vs 库内 {db_str}，偏差 {diff_float:.2f}% ≤ {float(tolerance_pct):.1f}%）",
                )
            )
        else:
            findings.append(
                AuditFindingOut(
                    level="FAIL",
                    category="NUMERIC",
                    metric=claim.label,
                    claimed_value=claimed_str,
                    db_value=db_str,
                    diff_pct=diff_float,
                    message=f"{claim.label} 超出 {float(tolerance_pct):.1f}% 容差红线（宣称 {claimed_str} vs 库内 {db_str}，偏差 {diff_float:.2f}%）",
                )
            )

    # 3. Unverified exact percentage market-share yellow flag
    has_authoritative_ev = False
    if draft is not None:
        has_authoritative_ev = any(
            ev.source_type in {"ANNOUNCEMENT", "REPORT", "OFFICIAL_PARTNER"}
            and bool((ev.title or "").strip())
            and bool((ev.url or ev.published_date or "").strip())
            for ev in draft.evidences
        )

    flagged_shares: set[str] = set()
    if draft is not None:
        for p in draft.products:
            if _DIRECT_PCT_RE.search(p.market_share or "") and not has_authoritative_ev:
                token = f"{p.product_name}:{p.market_share}"
                if token not in flagged_shares:
                    flagged_shares.add(token)
                    findings.append(
                        AuditFindingOut(
                            level="WARN",
                            category="MARKET_SHARE",
                            metric="市场份额口径",
                            claimed_value=p.market_share,
                            message=f"产品「{p.product_name}」包含精确百分比份额（{p.market_share}），但草稿未附带带日期/原文链接的公告或研报出处，请人工复核防编造",
                        )
                    )

    if not has_authoritative_ev:
        for sm in _EXACT_SHARE_RE.finditer(combined_text):
            pct_str = f"{sm.group(1)}%"
            if pct_str not in flagged_shares:
                flagged_shares.add(pct_str)
                findings.append(
                    AuditFindingOut(
                        level="WARN",
                        category="MARKET_SHARE",
                        metric="市场份额口径",
                        claimed_value=pct_str,
                        message=f"文本提及精确份额 {pct_str}（{sm.group(0).strip()}），请确认存在公开公告或券商研报依据",
                    )
                )

    passed_count = sum(1 for f in findings if f.level == "PASS")
    warn_count = sum(1 for f in findings if f.level == "WARN")
    fail_count = sum(1 for f in findings if f.level == "FAIL")

    if fail_count > 0:
        status = "FAIL"
        summary = f"审计拦截（FAIL）：发现 {fail_count} 项数值超差或占位符违规，{warn_count} 项警示，{passed_count} 项通过"
    elif warn_count > 0:
        status = "WARN"
        summary = f"审计警示（WARN）：{passed_count} 项核验通过，{warn_count} 项需人工确认"
    else:
        status = "PASS"
        summary = (
            f"审计通过（PASS）：{passed_count} 项关键数值均在 {float(tolerance_pct):.1f}% 容差内"
            if passed_count > 0
            else "审计通过（PASS）：未发现占位符、超差数值或可疑份额宣称"
        )

    return ReportAuditOut(
        status=status,  # type: ignore[arg-type]
        tolerance_pct=float(tolerance_pct),
        checked_claims_count=len(claims),
        passed_count=passed_count,
        warn_count=warn_count,
        fail_count=fail_count,
        findings=findings,
        summary=summary,
    )
