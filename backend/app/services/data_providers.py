"""Multi-source fallback data providers for A-share quotes and financial reports.

Design principles (docs/SPEC.md Section 4.1):
- Market quotes: AkShare Eastmoney batch -> Tencent batch quote -> Sina quote
- Financial reports: AkShare Eastmoney (quarterly + annual + fast R&D) -> AkShare Sina abstract -> Baostock
- Strict numeric sanitization: NaN / Inf / empty strings / negative PE or PB -> None
- Respects BYPASS_PROXY_FOR_CN_DATA via cn_data_network_context()
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
import logging
import math
import time
from typing import Any, Protocol

import requests

from ..config import cn_data_network_context

logger = logging.getLogger(__name__)

# In-memory cooldown when Eastmoney push2 explicitly reports IP rate limiting
_EM_SPOT_COOLDOWN_UNTIL: float = 0.0
_EM_SPOT_COOLDOWN_SECONDS: float = 300.0


def reset_provider_cooldowns() -> None:
    """Reset runtime cooldown flags (primarily used by tests)."""
    global _EM_SPOT_COOLDOWN_UNTIL
    _EM_SPOT_COOLDOWN_UNTIL = 0.0


def stock_code_to_market_prefix(stock_code: str) -> str:
    code = stock_code.strip()
    if code.startswith(("6", "9")):
        return "sh"
    if code.startswith(("4", "8")):
        return "bj"
    return "sz"


def stock_code_to_secucode(stock_code: str) -> str:
    prefix = stock_code_to_market_prefix(stock_code).upper()
    return f"{stock_code.strip()}.{prefix}"


def clean_float(
    val: Any,
    *,
    allow_negative: bool = True,
    allow_zero: bool = True,
    round_digits: int = 4,
) -> float | None:
    """Convert raw numeric value to finite float, or None for NaN/Inf/missing/invalid sign."""
    if val is None:
        return None
    if isinstance(val, bool):
        return None
    if isinstance(val, str):
        stripped = val.strip().replace(",", "").replace("%", "")
        if stripped in {"", "-", "--", "—", "nan", "NaN", "None", "null", "N/A", "False"}:
            return None
        try:
            num = float(stripped)
        except ValueError:
            return None
    else:
        try:
            num = float(val)
        except (TypeError, ValueError):
            return None

    if math.isnan(num) or math.isinf(num):
        return None
    if not allow_negative and num < 0:
        return None
    if not allow_zero and num == 0:
        return None
    return round(num, round_digits)


def _date_to_report_period(raw_date: Any, period_type: str) -> str | None:
    """Convert YYYY-MM-DD / YYYYMMDD / Timestamp to 2026Q3 or 2025FY."""
    if raw_date is None:
        return None
    s = str(raw_date).strip()
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        year, month = s[0:4], s[5:7]
    elif len(s) >= 8 and s[:8].isdigit():
        year, month = s[0:4], s[4:6]
    else:
        return None

    if period_type == "ANNUAL":
        return f"{year}FY" if month == "12" else None

    quarter_map = {"03": "Q1", "06": "Q2", "09": "Q3", "12": "Q4"}
    q = quarter_map.get(month)
    return f"{year}{q}" if q else None


def _normalize_date_str(raw_date: Any) -> str | None:
    if raw_date is None:
        return None
    s = str(raw_date).strip()
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        return s[:10]
    if len(s) >= 8 and s[:8].isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    return None


@dataclass(slots=True)
class MarketQuoteRecord:
    stock_code: str
    trade_date: str
    close_price: float | None
    pct_chg: float | None
    total_mv: float | None  # 亿元
    pe_ttm: float | None  # positive only, else None
    pb: float | None  # positive only, else None
    data_source: str


@dataclass(slots=True)
class FinancialReportRecord:
    stock_code: str
    report_period: str  # e.g. 2026Q3, 2025FY
    period_type: str  # QUARTER | ANNUAL
    revenue: float | None  # 亿元
    revenue_yoy: float | None  # %
    net_profit: float | None  # 归母净利润 亿元
    net_profit_yoy: float | None  # %
    gross_margin: float | None  # %
    net_margin: float | None  # %
    rd_ratio: float | None  # %
    roe: float | None  # %
    data_source: str


class MarketDataProvider(Protocol):
    name: str

    def fetch_quotes(self, stock_codes: list[str]) -> dict[str, MarketQuoteRecord]:
        ...


class FinancialDataProvider(Protocol):
    name: str

    def fetch_financials(self, stock_code: str) -> list[FinancialReportRecord]:
        ...


class AkShareEastmoneyMarketProvider:
    """Primary batch A-share market quote provider using AkShare Eastmoney spot endpoint."""

    name = "akshare_em"

    def fetch_quotes(self, stock_codes: list[str]) -> dict[str, MarketQuoteRecord]:
        global _EM_SPOT_COOLDOWN_UNTIL
        if not stock_codes:
            return {}
        now = time.monotonic()
        if now < _EM_SPOT_COOLDOWN_UNTIL:
            raise RuntimeError("Eastmoney push2 spot endpoint is in rate-limit cooldown")

        import akshare as ak

        target_set = {c.strip() for c in stock_codes}
        try:
            with cn_data_network_context():
                df = ak.stock_zh_a_spot_em()
        except Exception as exc:
            msg = str(exc)
            if "RateLimit" in type(exc).__name__ or "限流" in msg:
                _EM_SPOT_COOLDOWN_UNTIL = time.monotonic() + _EM_SPOT_COOLDOWN_SECONDS
            raise

        if df is None or df.empty or "代码" not in df.columns:
            return {}

        trade_date = date.today().isoformat()
        sub = df[df["代码"].astype(str).isin(target_set)]
        results: dict[str, MarketQuoteRecord] = {}
        for _, row in sub.iterrows():
            code = str(row["代码"]).strip()
            mv_raw = clean_float(row.get("总市值"), allow_negative=False, allow_zero=False)
            total_mv = round(mv_raw / 1e8, 2) if mv_raw is not None else None
            results[code] = MarketQuoteRecord(
                stock_code=code,
                trade_date=trade_date,
                close_price=clean_float(row.get("最新价"), allow_negative=False, allow_zero=False, round_digits=2),
                pct_chg=clean_float(row.get("涨跌幅"), allow_negative=True, round_digits=2),
                total_mv=total_mv,
                pe_ttm=clean_float(row.get("市盈率-动态"), allow_negative=False, allow_zero=False, round_digits=2),
                pb=clean_float(row.get("市净率"), allow_negative=False, allow_zero=False, round_digits=2),
                data_source=self.name,
            )
        return results


class TencentQuoteMarketProvider:
    """Fast & resilient batch A-share quote fallback using Tencent qt.gtimg.cn (auto-chunked for 50+ stocks)."""

    name = "tencent_qt"
    CHUNK_SIZE = 50

    def fetch_quotes(self, stock_codes: list[str]) -> dict[str, MarketQuoteRecord]:
        if not stock_codes:
            return {}

        results: dict[str, MarketQuoteRecord] = {}
        with cn_data_network_context():
            for i in range(0, len(stock_codes), self.CHUNK_SIZE):
                chunk = stock_codes[i : i + self.CHUNK_SIZE]
                symbols = [f"{stock_code_to_market_prefix(c)}{c.strip()}" for c in chunk]
                url = f"https://qt.gtimg.cn/q={','.join(symbols)}"
                resp = requests.get(
                    url,
                    timeout=10,
                    headers={"User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"},
                )
                resp.raise_for_status()

                for line in resp.text.splitlines():
                    line = line.strip()
                    if '="' not in line or "~" not in line:
                        continue
                    payload = line.split('="', 1)[1].rstrip('";')
                    parts = payload.split("~")
                    if len(parts) < 47:
                        continue
                    code = parts[2].strip()
                    if not code:
                        continue

                    raw_ts = parts[30].strip() if len(parts) > 30 else ""
                    if len(raw_ts) >= 8 and raw_ts[:8].isdigit():
                        trade_date = f"{raw_ts[:4]}-{raw_ts[4:6]}-{raw_ts[6:8]}"
                    else:
                        trade_date = date.today().isoformat()

                    close_price = clean_float(parts[3], allow_negative=False, allow_zero=False, round_digits=2)
                    if close_price is None:
                        close_price = clean_float(parts[4], allow_negative=False, allow_zero=False, round_digits=2)

                    pct_chg = clean_float(parts[32], allow_negative=True, round_digits=2)
                    pe_ttm = clean_float(parts[39], allow_negative=False, allow_zero=False, round_digits=2)
                    total_mv = clean_float(parts[45], allow_negative=False, allow_zero=False, round_digits=2)
                    pb = clean_float(parts[46], allow_negative=False, allow_zero=False, round_digits=2)

                    results[code] = MarketQuoteRecord(
                        stock_code=code,
                        trade_date=trade_date,
                        close_price=close_price,
                        pct_chg=pct_chg,
                        total_mv=total_mv,
                        pe_ttm=pe_ttm,
                        pb=pb,
                        data_source=self.name,
                    )
        return results


class SinaQuoteMarketProvider:
    """Secondary fallback for price & pct_chg via Sina HQ quote API (auto-chunked)."""

    name = "akshare_sina"
    CHUNK_SIZE = 50

    def fetch_quotes(self, stock_codes: list[str]) -> dict[str, MarketQuoteRecord]:
        if not stock_codes:
            return {}
        results: dict[str, MarketQuoteRecord] = {}
        with cn_data_network_context():
            for i in range(0, len(stock_codes), self.CHUNK_SIZE):
                chunk = stock_codes[i : i + self.CHUNK_SIZE]
                symbols = [f"{stock_code_to_market_prefix(c)}{c.strip()}" for c in chunk]
                url = f"https://hq.sinajs.cn/list={','.join(symbols)}"
                resp = requests.get(
                    url,
                    timeout=10,
                    headers={"User-Agent": "Mozilla/5.0", "Referer": "https://finance.sina.com.cn"},
                )
                resp.raise_for_status()

                for line in resp.text.splitlines():
                    if '="' not in line:
                        continue
                    lhs, rhs = line.split('="', 1)
                    code = lhs.split("_")[-1][2:]
                    parts = rhs.rstrip('";').split(",")
                    if len(parts) < 32 or not code:
                        continue
                    prev_close = clean_float(parts[2], allow_negative=False, allow_zero=False)
                    price = clean_float(parts[3], allow_negative=False, allow_zero=False, round_digits=2) or prev_close
                    pct_chg = None
                    if price is not None and prev_close:
                        pct_chg = round((price - prev_close) / prev_close * 100.0, 2)
                    trade_date = parts[30].strip() if len(parts[30].strip()) == 10 else date.today().isoformat()
                    results[code] = MarketQuoteRecord(
                        stock_code=code,
                        trade_date=trade_date,
                        close_price=price,
                        pct_chg=pct_chg,
                        total_mv=None,
                        pe_ttm=None,
                        pb=None,
                        data_source=self.name,
                    )
        return results


class EastmoneyFinancialProvider:
    """Primary financial provider using Eastmoney single-quarter + annual indicators + fast R&D fetch."""

    name = "akshare_em"

    def _fetch_rd_expense_map(self, stock_code: str, report_dates: list[str]) -> dict[str, float]:
        """Fetch cumulative RESEARCH_EXPENSE (元) for selected report dates in one lightweight call."""
        if not report_dates:
            return {}
        symbol_upper = f"{stock_code_to_market_prefix(stock_code).upper()}{stock_code}"
        unique_dates = sorted(set(report_dates), reverse=True)
        # Also include prior quarters in the same year so we can compute single-quarter R&D
        expanded_dates: set[str] = set(unique_dates)
        for d in unique_dates:
            year = d[:4]
            month = d[5:7]
            if month == "06":
                expanded_dates.add(f"{year}-03-31")
            elif month == "09":
                expanded_dates.add(f"{year}-06-30")
            elif month == "12":
                expanded_dates.add(f"{year}-09-30")
        date_list = sorted(expanded_dates, reverse=True)

        rd_map: dict[str, float] = {}
        try:
            with cn_data_network_context():
                # Chunk 5 dates per call as expected by Eastmoney lrbAjaxNew
                for i in range(0, min(len(date_list), 15), 5):
                    chunk = ",".join(date_list[i : i + 5])
                    resp = requests.get(
                        "https://emweb.securities.eastmoney.com/PC_HSF10/NewFinanceAnalysis/lrbAjaxNew",
                        params={
                            "companyType": "4",
                            "reportDateType": "0",
                            "reportType": "1",
                            "code": symbol_upper,
                            "dates": chunk,
                        },
                        timeout=8,
                        headers={"User-Agent": "Mozilla/5.0"},
                    )
                    if resp.status_code != 200:
                        continue
                    data = resp.json().get("data") or []
                    for item in data:
                        d_str = _normalize_date_str(item.get("REPORT_DATE"))
                        rd_val = clean_float(item.get("RESEARCH_EXPENSE"), allow_negative=False)
                        if d_str and rd_val is not None:
                            rd_map[d_str] = rd_val
        except Exception as exc:
            logger.debug("Optional R&D fetch skipped for %s: %s", stock_code, exc)
        return rd_map

    def _compute_single_quarter_rd_ratio(
        self,
        report_date: str,
        quarter_revenue_yuan: float | None,
        cum_rd_map: dict[str, float],
    ) -> float | None:
        if not quarter_revenue_yuan or quarter_revenue_yuan <= 0 or report_date not in cum_rd_map:
            return None
        year = report_date[:4]
        month = report_date[5:7]
        curr_rd = cum_rd_map[report_date]
        if month == "03":
            q_rd = curr_rd
        else:
            prev_month_map = {"06": "03-31", "09": "06-30", "12": "09-30"}
            prev_date = f"{year}-{prev_month_map[month]}" if month in prev_month_map else None
            if not prev_date or prev_date not in cum_rd_map:
                return None
            q_rd = curr_rd - cum_rd_map[prev_date]
        if q_rd < 0:
            return None
        return round(q_rd / quarter_revenue_yuan * 100.0, 2)

    def fetch_financials(self, stock_code: str) -> list[FinancialReportRecord]:
        import akshare as ak

        secucode = stock_code_to_secucode(stock_code)
        with cn_data_network_context():
            df_q = ak.stock_financial_analysis_indicator_em(symbol=secucode, indicator="按单季度")
            df_r = ak.stock_financial_analysis_indicator_em(symbol=secucode, indicator="按报告期")

        q_rows = df_q.head(4) if df_q is not None and not df_q.empty else None
        a_rows = None
        if df_r is not None and not df_r.empty and "REPORT_DATE" in df_r.columns:
            mask = df_r["REPORT_DATE"].astype(str).str.contains("-12-31", na=False)
            if "REPORT_TYPE" in df_r.columns:
                mask = mask | (df_r["REPORT_TYPE"].astype(str) == "年报")
            a_rows = df_r[mask].head(3)

        needed_dates: list[str] = []
        if q_rows is not None:
            for _, row in q_rows.iterrows():
                d = _normalize_date_str(row.get("REPORT_DATE"))
                if d:
                    needed_dates.append(d)
        if a_rows is not None:
            for _, row in a_rows.iterrows():
                d = _normalize_date_str(row.get("REPORT_DATE"))
                if d:
                    needed_dates.append(d)

        cum_rd_map = self._fetch_rd_expense_map(stock_code, needed_dates)
        records: list[FinancialReportRecord] = []

        if q_rows is not None:
            for _, row in q_rows.iterrows():
                d_str = _normalize_date_str(row.get("REPORT_DATE"))
                period = _date_to_report_period(d_str, "QUARTER")
                if not period or not d_str:
                    continue
                rev_yuan = clean_float(row.get("TOTALOPERATEREVE"), allow_negative=False)
                np_yuan = clean_float(row.get("PARENTNETPROFIT"), allow_negative=True)
                rd_ratio = self._compute_single_quarter_rd_ratio(d_str, rev_yuan, cum_rd_map)
                records.append(
                    FinancialReportRecord(
                        stock_code=stock_code,
                        report_period=period,
                        period_type="QUARTER",
                        revenue=round(rev_yuan / 1e8, 2) if rev_yuan is not None else None,
                        revenue_yoy=clean_float(row.get("TOTALOPERATEREVETZ"), round_digits=2),
                        net_profit=round(np_yuan / 1e8, 2) if np_yuan is not None else None,
                        net_profit_yoy=clean_float(row.get("PARENTNETPROFITTZ"), round_digits=2),
                        gross_margin=clean_float(row.get("GROSS_PROFIT_RATIO"), round_digits=2),
                        net_margin=clean_float(row.get("NET_PROFIT_RATIO"), round_digits=2),
                        rd_ratio=rd_ratio,
                        roe=clean_float(row.get("ROE_DILUTED"), round_digits=2),
                        data_source=self.name,
                    )
                )

        if a_rows is not None:
            for _, row in a_rows.iterrows():
                d_str = _normalize_date_str(row.get("REPORT_DATE"))
                period = _date_to_report_period(d_str, "ANNUAL")
                if not period or not d_str:
                    continue
                rev_yuan = clean_float(row.get("TOTALOPERATEREVE"), allow_negative=False)
                np_yuan = clean_float(row.get("PARENTNETPROFIT"), allow_negative=True)
                rd_ratio = None
                if rev_yuan and rev_yuan > 0 and d_str in cum_rd_map:
                    rd_ratio = round(cum_rd_map[d_str] / rev_yuan * 100.0, 2)
                records.append(
                    FinancialReportRecord(
                        stock_code=stock_code,
                        report_period=period,
                        period_type="ANNUAL",
                        revenue=round(rev_yuan / 1e8, 2) if rev_yuan is not None else None,
                        revenue_yoy=clean_float(row.get("TOTALOPERATEREVETZ"), round_digits=2),
                        net_profit=round(np_yuan / 1e8, 2) if np_yuan is not None else None,
                        net_profit_yoy=clean_float(row.get("PARENTNETPROFITTZ"), round_digits=2),
                        gross_margin=clean_float(row.get("XSMLL"), round_digits=2),
                        net_margin=clean_float(row.get("XSJLL"), round_digits=2),
                        rd_ratio=rd_ratio,
                        roe=clean_float(row.get("ROEJQ"), round_digits=2),
                        data_source=self.name,
                    )
                )

        return records


class SinaFinancialProvider:
    """Fallback financial provider using AkShare Sina financial abstract."""

    name = "akshare_sina"

    def fetch_financials(self, stock_code: str) -> list[FinancialReportRecord]:
        import akshare as ak

        with cn_data_network_context():
            df = ak.stock_financial_abstract(symbol=stock_code)

        if df is None or df.empty or "指标" not in df.columns:
            return []

        date_cols = sorted(
            [c for c in df.columns if len(str(c)) == 8 and str(c).isdigit()],
            key=str,
            reverse=True,
        )
        if not date_cols:
            return []

        def _metric_row(metric_name: str) -> dict[str, float | None]:
            sub = df[df["指标"] == metric_name]
            if sub.empty:
                return {}
            row = sub.iloc[0]
            return {c: clean_float(row.get(c)) for c in date_cols}

        rev_cum = _metric_row("营业总收入")
        np_cum = _metric_row("归母净利润")
        gm_map = _metric_row("销售毛利率")
        nm_map = _metric_row("销售净利率")
        roe_map = _metric_row("净资产收益率(ROE)")

        def _single_q(cum_map: dict[str, float | None], d: str) -> float | None:
            curr = cum_map.get(d)
            if curr is None:
                return None
            year, mmdd = d[:4], d[4:]
            if mmdd == "0331":
                return curr
            prev_map = {"0630": f"{year}0331", "0930": f"{year}0630", "1231": f"{year}0930"}
            prev_key = prev_map.get(mmdd)
            if not prev_key or cum_map.get(prev_key) is None:
                return None
            return curr - cum_map[prev_key]  # type: ignore[operator]

        def _yoy(curr: float | None, prev: float | None) -> float | None:
            if curr is None or prev is None or prev == 0:
                return None
            return round((curr - prev) / abs(prev) * 100.0, 2)

        records: list[FinancialReportRecord] = []

        # Latest 4 single quarters
        for d in date_cols[:4]:
            period = _date_to_report_period(d, "QUARTER")
            if not period:
                continue
            prev_year_d = f"{int(d[:4]) - 1}{d[4:]}"
            q_rev = _single_q(rev_cum, d)
            q_rev_prev = _single_q(rev_cum, prev_year_d)
            q_np = _single_q(np_cum, d)
            q_np_prev = _single_q(np_cum, prev_year_d)
            records.append(
                FinancialReportRecord(
                    stock_code=stock_code,
                    report_period=period,
                    period_type="QUARTER",
                    revenue=round(q_rev / 1e8, 2) if q_rev is not None else None,
                    revenue_yoy=_yoy(q_rev, q_rev_prev),
                    net_profit=round(q_np / 1e8, 2) if q_np is not None else None,
                    net_profit_yoy=_yoy(q_np, q_np_prev),
                    gross_margin=round(gm_map[d], 2) if gm_map.get(d) is not None else None,
                    net_margin=round(nm_map[d], 2) if nm_map.get(d) is not None else None,
                    rd_ratio=None,
                    roe=round(roe_map[d], 2) if roe_map.get(d) is not None else None,
                    data_source=self.name,
                )
            )

        # Latest 3 annual periods
        annual_cols = [c for c in date_cols if c.endswith("1231")][:3]
        for d in annual_cols:
            period = _date_to_report_period(d, "ANNUAL")
            if not period:
                continue
            prev_year_d = f"{int(d[:4]) - 1}1231"
            a_rev = rev_cum.get(d)
            a_np = np_cum.get(d)
            records.append(
                FinancialReportRecord(
                    stock_code=stock_code,
                    report_period=period,
                    period_type="ANNUAL",
                    revenue=round(a_rev / 1e8, 2) if a_rev is not None else None,
                    revenue_yoy=_yoy(a_rev, rev_cum.get(prev_year_d)),
                    net_profit=round(a_np / 1e8, 2) if a_np is not None else None,
                    net_profit_yoy=_yoy(a_np, np_cum.get(prev_year_d)),
                    gross_margin=round(gm_map[d], 2) if gm_map.get(d) is not None else None,
                    net_margin=round(nm_map[d], 2) if nm_map.get(d) is not None else None,
                    rd_ratio=None,
                    roe=round(roe_map[d], 2) if roe_map.get(d) is not None else None,
                    data_source=self.name,
                )
            )

        return records


class BaostockFinancialProvider:
    """Third fallback financial provider using Baostock quarterly profit & growth endpoints."""

    name = "baostock"

    def fetch_financials(self, stock_code: str) -> list[FinancialReportRecord]:
        import baostock as bs

        prefix = stock_code_to_market_prefix(stock_code)
        if prefix == "bj":
            return []
        bs_code = f"{prefix}.{stock_code}"
        curr_year = datetime.now().year
        records: list[FinancialReportRecord] = []

        with cn_data_network_context():
            lg = bs.login()
            if lg.error_code != "0":
                raise RuntimeError(f"Baostock login failed: {lg.error_msg}")
            try:
                quarters: list[tuple[int, int]] = []
                for y in range(curr_year, curr_year - 3, -1):
                    for q in (4, 3, 2, 1):
                        quarters.append((y, q))

                found_q = 0
                for y, q in quarters:
                    if found_q >= 4:
                        break
                    rs = bs.query_profit_data(code=bs_code, year=y, quarter=q)
                    rows: list[dict[str, str]] = []
                    while rs.error_code == "0" and rs.next():
                        rows.append(dict(zip(rs.fields, rs.get_row_data())))
                    if not rows:
                        continue
                    row = rows[0]
                    rev = clean_float(row.get("MBRevenue"), allow_negative=False)
                    np_val = clean_float(row.get("netProfit"), allow_negative=True)
                    gm = clean_float(row.get("gpMargin"))
                    nm = clean_float(row.get("npMargin"))
                    roe = clean_float(row.get("roeAvg"))
                    records.append(
                        FinancialReportRecord(
                            stock_code=stock_code,
                            report_period=f"{y}Q{q}",
                            period_type="QUARTER",
                            revenue=round(rev / 1e8, 2) if rev is not None else None,
                            revenue_yoy=None,
                            net_profit=round(np_val / 1e8, 2) if np_val is not None else None,
                            net_profit_yoy=None,
                            gross_margin=round(gm * 100, 2) if gm is not None and abs(gm) <= 1.5 else gm,
                            net_margin=round(nm * 100, 2) if nm is not None and abs(nm) <= 1.5 else nm,
                            rd_ratio=None,
                            roe=round(roe * 100, 2) if roe is not None and abs(roe) <= 1.5 else roe,
                            data_source=self.name,
                        )
                    )
                    found_q += 1
            finally:
                bs.logout()

        return records


def default_market_providers() -> list[MarketDataProvider]:
    return [
        AkShareEastmoneyMarketProvider(),
        TencentQuoteMarketProvider(),
        SinaQuoteMarketProvider(),
    ]


def default_financial_providers() -> list[FinancialDataProvider]:
    return [
        EastmoneyFinancialProvider(),
        SinaFinancialProvider(),
        BaostockFinancialProvider(),
    ]


def lookup_stock_profile(stock_code: str) -> tuple[str | None, MarketQuoteRecord | None]:
    """Quickly fetch an A-share stock's official short name + latest quote via Tencent qt endpoint."""
    code = stock_code.strip()
    if len(code) != 6 or not code.isdigit():
        return None, None
    symbol = f"{stock_code_to_market_prefix(code)}{code}"
    url = f"https://qt.gtimg.cn/q={symbol}"
    try:
        with cn_data_network_context():
            resp = requests.get(
                url,
                timeout=8,
                headers={"User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"},
            )
            resp.raise_for_status()
        for line in resp.text.splitlines():
            if '="' not in line or "~" not in line:
                continue
            payload = line.split('="', 1)[1].rstrip('";')
            parts = payload.split("~")
            if len(parts) < 47:
                continue
            name = parts[1].strip() or None
            raw_ts = parts[30].strip() if len(parts) > 30 else ""
            trade_date = (
                f"{raw_ts[:4]}-{raw_ts[4:6]}-{raw_ts[6:8]}"
                if len(raw_ts) >= 8 and raw_ts[:8].isdigit()
                else date.today().isoformat()
            )
            close_price = clean_float(parts[3], allow_negative=False, allow_zero=False, round_digits=2) or clean_float(
                parts[4], allow_negative=False, allow_zero=False, round_digits=2
            )
            quote = MarketQuoteRecord(
                stock_code=code,
                trade_date=trade_date,
                close_price=close_price,
                pct_chg=clean_float(parts[32], allow_negative=True, round_digits=2),
                total_mv=clean_float(parts[45], allow_negative=False, allow_zero=False, round_digits=2),
                pe_ttm=clean_float(parts[39], allow_negative=False, allow_zero=False, round_digits=2),
                pb=clean_float(parts[46], allow_negative=False, allow_zero=False, round_digits=2),
                data_source="tencent_qt",
            )
            return name, quote
    except Exception as exc:
        logger.warning("Quick stock lookup failed for %s: %s", code, exc)
    return None, None
