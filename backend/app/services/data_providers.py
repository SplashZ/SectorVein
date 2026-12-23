"""Multi-source fallback data providers for A-share quotes, industry resolution, and financial reports.

Design principles (docs/SPEC.md Section 4.1 & M6 upgrades):
- Market quotes: AkShare Eastmoney batch (subprocess-guarded + circuit breaker)
  -> Tencent batch quote (throttled Session, chunked 50/req, with turnover/amount/circ_mv)
  -> Sina quote (throttled Session)
- Industry resolution: Eastmoney slist (spt=1, throttled Session) with graceful None fallback
- Financial reports: AkShare Eastmoney (quarterly + annual + throttled R&D fetch)
  -> AkShare Sina abstract -> Baostock (skipping BSE)
- Strict numeric sanitization: NaN / Inf / empty strings / negative PE or PB -> None
- NFKC stock name normalization ("京东方Ａ" -> "京东方A", "五 粮 液" -> "五粮液")
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import logging
import math
import multiprocessing
import time
from typing import Any, Protocol
import unicodedata

from ..config import (
    akshare_full_market_timeout_seconds,
    bypass_proxy_for_cn_data,
    cn_data_network_context,
)
from .http_client import (
    CircuitBreakerOpenError,
    get_circuit_breaker,
    record_provider_run,
    reset_http_runtime_state,
    throttled_get,
    throttled_get_json,
)

logger = logging.getLogger(__name__)

_CN_TZ = timezone(timedelta(hours=8))


def _cn_today_iso() -> str:
    return datetime.now(_CN_TZ).date().isoformat()


def _cn_current_year() -> int:
    return datetime.now(_CN_TZ).year


def reset_provider_cooldowns() -> None:
    """Reset runtime cooldowns, throttles, and circuit breakers (primarily used by tests)."""
    reset_http_runtime_state()


def normalize_stock_name(name: str | None) -> str:
    """Apply NFKC width normalization and strip embedded whitespace (e.g. '京东方Ａ' -> '京东方A')."""
    if not name:
        return ""
    return "".join(unicodedata.normalize("NFKC", str(name)).split())


def stock_code_to_market_prefix(stock_code: str) -> str:
    code = stock_code.strip()
    if code.startswith(("4", "8", "92")):
        return "bj"
    if code.startswith(("6", "9")):
        return "sh"
    return "sz"


def stock_code_to_secucode(stock_code: str) -> str:
    prefix = stock_code_to_market_prefix(stock_code).upper()
    return f"{stock_code.strip()}.{prefix}"


def stock_code_to_em_secid(stock_code: str) -> str:
    """Map 6-digit A-share code to Eastmoney secid ('1.600519' for SH, '0.000034' for SZ/BJ)."""
    code = stock_code.strip()
    prefix = stock_code_to_market_prefix(code)
    market_num = "1" if prefix == "sh" else "0"
    return f"{market_num}.{code}"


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


def _format_tencent_timestamp(raw_ts: str) -> tuple[str, str | None]:
    ts = raw_ts.strip()
    if len(ts) >= 14 and ts[:14].isdigit():
        trade_date = f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"
        provider_ts = f"{trade_date} {ts[8:10]}:{ts[10:12]}:{ts[12:14]}"
        return trade_date, provider_ts
    if len(ts) >= 8 and ts[:8].isdigit():
        trade_date = f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"
        return trade_date, trade_date
    return _cn_today_iso(), None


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
    turnover_rate: float | None = None  # %
    amount: float | None = None  # 亿元
    circ_mv: float | None = None  # 亿元
    main_net_inflow: float | None = None  # 亿元
    provider_timestamp: str | None = None
    is_stale: bool = False
    fallback_from: str | None = None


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


def _akshare_spot_em_worker(conn: Any, target_codes: list[str], bypass_proxy: bool) -> None:
    """Isolated subprocess worker for full-market AkShare Eastmoney spot pull."""
    try:
        import akshare as ak

        with cn_data_network_context(force_bypass=bypass_proxy):
            df = ak.stock_zh_a_spot_em()

        if df is None or df.empty or "代码" not in df.columns:
            conn.send((True, []))
            return

        target_set = set(target_codes)
        sub = df[df["代码"].astype(str).isin(target_set)]
        rows: list[dict[str, Any]] = []
        for _, row in sub.iterrows():
            rows.append(
                {
                    "code": str(row["代码"]).strip(),
                    "close_price": row.get("最新价"),
                    "pct_chg": row.get("涨跌幅"),
                    "total_mv": row.get("总市值"),
                    "circ_mv": row.get("流通市值"),
                    "pe_ttm": row.get("市盈率-动态"),
                    "pb": row.get("市净率"),
                    "turnover_rate": row.get("换手率"),
                    "amount": row.get("成交额"),
                }
            )
        conn.send((True, rows))
    except BaseException as exc:  # noqa: BLE001
        try:
            conn.send((False, f"{type(exc).__name__}: {exc}"))
        except BaseException:  # noqa: BLE001
            pass
    finally:
        conn.close()


def _fetch_em_spot_rows_with_timeout(target_codes: list[str], timeout_seconds: float) -> list[dict[str, Any]]:
    """Run full-market AkShare spot pull in a spawn subprocess with hard timeout & reap."""
    ctx = multiprocessing.get_context("spawn")
    parent_conn, child_conn = ctx.Pipe(duplex=False)
    proc = ctx.Process(
        target=_akshare_spot_em_worker,
        args=(child_conn, target_codes, bypass_proxy_for_cn_data()),
        name="sectorvein-em-spot",
        daemon=True,
    )
    proc.start()
    child_conn.close()
    try:
        if not parent_conn.poll(timeout_seconds):
            proc.terminate()
            proc.join(1.5)
            if proc.is_alive():
                proc.kill()
                proc.join(1.0)
            raise TimeoutError(f"Eastmoney full-market spot pull exceeded {timeout_seconds:.0f}s hard timeout")
        try:
            ok, payload = parent_conn.recv()
        except EOFError as exc:
            raise RuntimeError("Eastmoney spot subprocess terminated without payload") from exc
    finally:
        parent_conn.close()
        if proc.is_alive():
            proc.terminate()
            proc.join(1.0)
            if proc.is_alive():
                proc.kill()
                proc.join(0.5)

    if not ok:
        raise RuntimeError(str(payload))
    return payload


class AkShareEastmoneyMarketProvider:
    """Primary batch A-share market quote provider using AkShare Eastmoney spot endpoint."""

    name = "akshare_em"
    host_key = "eastmoney_spot"

    def fetch_quotes(self, stock_codes: list[str]) -> dict[str, MarketQuoteRecord]:
        if not stock_codes:
            return {}

        cb = get_circuit_breaker(self.host_key)
        if not cb.allow_request():
            err = CircuitBreakerOpenError(self.host_key, cb.retry_after_seconds())
            record_provider_run(host_key=self.host_key, operation="spot_em", success=False, latency_ms=0, error=err)
            raise err

        target_list = sorted({c.strip() for c in stock_codes if c and c.strip()})
        t0 = time.monotonic()
        try:
            rows = _fetch_em_spot_rows_with_timeout(target_list, akshare_full_market_timeout_seconds())
        except Exception as exc:
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            msg = str(exc)
            is_limit = "RateLimit" in msg or "限流" in msg or isinstance(exc, TimeoutError)
            cb.record_failure(msg, force_open=is_limit)
            record_provider_run(
                host_key=self.host_key,
                operation="spot_em",
                success=False,
                latency_ms=elapsed_ms,
                error=exc,
            )
            raise

        elapsed_ms = int((time.monotonic() - t0) * 1000)
        cb.record_success()
        record_provider_run(host_key=self.host_key, operation="spot_em", success=True, latency_ms=elapsed_ms)

        trade_date = _cn_today_iso()
        provider_ts = datetime.now(_CN_TZ).strftime("%Y-%m-%d %H:%M:%S")
        results: dict[str, MarketQuoteRecord] = {}
        for row in rows:
            code = str(row["code"]).strip()
            mv_raw = clean_float(row.get("total_mv"), allow_negative=False, allow_zero=False)
            circ_raw = clean_float(row.get("circ_mv"), allow_negative=False, allow_zero=False)
            amt_raw = clean_float(row.get("amount"), allow_negative=False, allow_zero=True)
            results[code] = MarketQuoteRecord(
                stock_code=code,
                trade_date=trade_date,
                close_price=clean_float(row.get("close_price"), allow_negative=False, allow_zero=False, round_digits=2),
                pct_chg=clean_float(row.get("pct_chg"), allow_negative=True, round_digits=2),
                total_mv=round(mv_raw / 1e8, 2) if mv_raw is not None else None,
                pe_ttm=clean_float(row.get("pe_ttm"), allow_negative=False, allow_zero=False, round_digits=2),
                pb=clean_float(row.get("pb"), allow_negative=False, allow_zero=False, round_digits=2),
                turnover_rate=clean_float(row.get("turnover_rate"), allow_negative=False, round_digits=2),
                amount=round(amt_raw / 1e8, 2) if amt_raw is not None else None,
                circ_mv=round(circ_raw / 1e8, 2) if circ_raw is not None else None,
                provider_timestamp=provider_ts,
                data_source=self.name,
            )
        return results


def _parse_tencent_quote_line(line: str, data_source: str = "tencent_qt") -> tuple[str | None, MarketQuoteRecord | None]:
    stripped = line.strip()
    if '="' not in stripped or "~" not in stripped:
        return None, None
    payload = stripped.split('="', 1)[1].rstrip('";')
    parts = payload.split("~")
    if len(parts) < 47:
        return None, None
    code = parts[2].strip()
    if not code:
        return None, None

    name = normalize_stock_name(parts[1]) or None
    trade_date, provider_ts = _format_tencent_timestamp(parts[30] if len(parts) > 30 else "")

    close_price = clean_float(parts[3], allow_negative=False, allow_zero=False, round_digits=2)
    if close_price is None:
        close_price = clean_float(parts[4], allow_negative=False, allow_zero=False, round_digits=2)

    pct_chg = clean_float(parts[32], allow_negative=True, round_digits=2)
    # Field 37 is turnover in 万元 (10,000 CNY); convert to 亿元 (/ 10000)
    amount_wan = clean_float(parts[37], allow_negative=False, allow_zero=True)
    amount_yi = round(amount_wan / 10000.0, 2) if amount_wan is not None else None
    turnover_rate = clean_float(parts[38], allow_negative=False, allow_zero=True, round_digits=2)
    pe_ttm = clean_float(parts[39], allow_negative=False, allow_zero=False, round_digits=2)
    circ_mv = clean_float(parts[44], allow_negative=False, allow_zero=False, round_digits=2)
    total_mv = clean_float(parts[45], allow_negative=False, allow_zero=False, round_digits=2)
    pb = clean_float(parts[46], allow_negative=False, allow_zero=False, round_digits=2)

    record = MarketQuoteRecord(
        stock_code=code,
        trade_date=trade_date,
        close_price=close_price,
        pct_chg=pct_chg,
        total_mv=total_mv,
        pe_ttm=pe_ttm,
        pb=pb,
        turnover_rate=turnover_rate,
        amount=amount_yi,
        circ_mv=circ_mv,
        provider_timestamp=provider_ts,
        data_source=data_source,
    )
    return name, record


class TencentQuoteMarketProvider:
    """Fast & resilient batch A-share quote provider using Tencent qt.gtimg.cn (auto-chunked 50/req)."""

    name = "tencent_qt"
    host_key = "tencent_qt"
    CHUNK_SIZE = 50

    def fetch_quotes(self, stock_codes: list[str]) -> dict[str, MarketQuoteRecord]:
        if not stock_codes:
            return {}

        results: dict[str, MarketQuoteRecord] = {}
        for i in range(0, len(stock_codes), self.CHUNK_SIZE):
            chunk = stock_codes[i : i + self.CHUNK_SIZE]
            symbols = [f"{stock_code_to_market_prefix(c)}{c.strip()}" for c in chunk]
            url = f"https://qt.gtimg.cn/q={','.join(symbols)}"
            resp = throttled_get(
                url,
                host_key=self.host_key,
                operation="tencent_batch_quote",
                headers={"Referer": "https://gu.qq.com/"},
                timeout=(5.0, 10.0),
            )
            for line in resp.text.splitlines():
                _name, rec = _parse_tencent_quote_line(line, data_source=self.name)
                if rec is not None:
                    results[rec.stock_code] = rec
        return results


class SinaQuoteMarketProvider:
    """Secondary fallback for price, pct_chg & amount via Sina HQ quote API (auto-chunked)."""

    name = "akshare_sina"
    host_key = "sina_hq"
    CHUNK_SIZE = 50

    def fetch_quotes(self, stock_codes: list[str]) -> dict[str, MarketQuoteRecord]:
        if not stock_codes:
            return {}
        results: dict[str, MarketQuoteRecord] = {}
        for i in range(0, len(stock_codes), self.CHUNK_SIZE):
            chunk = stock_codes[i : i + self.CHUNK_SIZE]
            symbols = [f"{stock_code_to_market_prefix(c)}{c.strip()}" for c in chunk]
            url = f"https://hq.sinajs.cn/list={','.join(symbols)}"
            resp = throttled_get(
                url,
                host_key=self.host_key,
                operation="sina_batch_quote",
                headers={"Referer": "https://finance.sina.com.cn"},
                timeout=(5.0, 10.0),
            )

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
                amount_yuan = clean_float(parts[9], allow_negative=False, allow_zero=True)
                amount_yi = round(amount_yuan / 1e8, 2) if amount_yuan is not None else None
                date_part = parts[30].strip()
                time_part = parts[31].strip()
                trade_date = date_part if len(date_part) == 10 else _cn_today_iso()
                provider_ts = f"{trade_date} {time_part}" if len(time_part) == 8 else trade_date
                results[code] = MarketQuoteRecord(
                    stock_code=code,
                    trade_date=trade_date,
                    close_price=price,
                    pct_chg=pct_chg,
                    total_mv=None,
                    pe_ttm=None,
                    pb=None,
                    amount=amount_yi,
                    provider_timestamp=provider_ts,
                    data_source=self.name,
                )
        return results


class EastmoneyFinancialProvider:
    """Primary financial provider using Eastmoney single-quarter + annual indicators + throttled R&D fetch."""

    name = "akshare_em"

    def _fetch_rd_expense_map(self, stock_code: str, report_dates: list[str]) -> dict[str, float]:
        """Fetch cumulative RESEARCH_EXPENSE (元) for selected report dates via throttled Session."""
        if not report_dates:
            return {}
        symbol_upper = f"{stock_code_to_market_prefix(stock_code).upper()}{stock_code}"
        unique_dates = sorted(set(report_dates), reverse=True)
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
            for i in range(0, min(len(date_list), 15), 5):
                chunk = ",".join(date_list[i : i + 5])
                payload = throttled_get_json(
                    "https://emweb.securities.eastmoney.com/PC_HSF10/NewFinanceAnalysis/lrbAjaxNew",
                    host_key="eastmoney_emweb",
                    operation="em_rd_expense",
                    params={
                        "companyType": "4",
                        "reportDateType": "0",
                        "reportType": "1",
                        "code": symbol_upper,
                        "dates": chunk,
                    },
                    timeout=(5.0, 8.0),
                )
                data = (payload.get("data") or []) if isinstance(payload, dict) else []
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

        cb = get_circuit_breaker("eastmoney_financial")
        if not cb.allow_request():
            raise CircuitBreakerOpenError("eastmoney_financial", cb.retry_after_seconds())

        secucode = stock_code_to_secucode(stock_code)
        t0 = time.monotonic()
        try:
            with cn_data_network_context():
                df_q = ak.stock_financial_analysis_indicator_em(symbol=secucode, indicator="按单季度")
                df_r = ak.stock_financial_analysis_indicator_em(symbol=secucode, indicator="按报告期")
        except Exception as exc:
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            cb.record_failure(str(exc))
            record_provider_run(
                host_key="eastmoney_financial",
                operation="em_financial_indicator",
                success=False,
                latency_ms=elapsed_ms,
                error=exc,
            )
            raise

        elapsed_ms = int((time.monotonic() - t0) * 1000)
        cb.record_success()
        record_provider_run(
            host_key="eastmoney_financial",
            operation="em_financial_indicator",
            success=True,
            latency_ms=elapsed_ms,
        )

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
    """Third fallback financial provider using Baostock quarterly profit endpoints."""

    name = "baostock"

    def fetch_financials(self, stock_code: str) -> list[FinancialReportRecord]:
        import baostock as bs

        prefix = stock_code_to_market_prefix(stock_code)
        if prefix == "bj":
            return []
        bs_code = f"{prefix}.{stock_code}"
        curr_year = _cn_current_year()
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


def resolve_stock_industry(stock_code: str) -> str | None:
    """Resolve an A-share stock's primary industry board via Eastmoney slist (spt=1).

    Gracefully returns None on any network/throttle failure without raising.
    """
    code = stock_code.strip()
    if len(code) != 6 or not code.isdigit():
        return None
    secid = stock_code_to_em_secid(code)
    try:
        payload = throttled_get_json(
            "https://push2.eastmoney.com/api/qt/slist/get",
            host_key="eastmoney_push2",
            operation="resolve_industry_board",
            params={
                "secid": secid,
                "spt": "1",
                "pi": "0",
                "pz": "20",
                "fields": "f12,f13,f14",
                "fltt": "2",
                "po": "1",
            },
            timeout=(4.0, 6.0),
        )
    except Exception as exc:
        logger.debug("Eastmoney industry board lookup failed for %s: %s", code, exc)
        return None

    data = payload.get("data") if isinstance(payload, dict) else None
    diff = data.get("diff") if isinstance(data, dict) else None
    rows = list(diff.values()) if isinstance(diff, dict) else (diff if isinstance(diff, list) else [])
    for row in rows:
        if not isinstance(row, dict):
            continue
        if row.get("f13") in (90, "90"):
            board_name = row.get("f14")
            if isinstance(board_name, str) and board_name.strip() and board_name.strip() != "-":
                return board_name.strip()
    return None


def lookup_stock_profile(stock_code: str) -> tuple[str | None, MarketQuoteRecord | None]:
    """Quickly fetch an A-share stock's normalized short name + latest quote via Tencent qt endpoint."""
    code = stock_code.strip()
    if len(code) != 6 or not code.isdigit():
        return None, None
    symbol = f"{stock_code_to_market_prefix(code)}{code}"
    url = f"https://qt.gtimg.cn/q={symbol}"
    try:
        resp = throttled_get(
            url,
            host_key="tencent_qt",
            operation="stock_lookup",
            headers={"Referer": "https://gu.qq.com/"},
            timeout=(4.0, 8.0),
        )
        for line in resp.text.splitlines():
            name, quote = _parse_tencent_quote_line(line, data_source="tencent_qt")
            if quote is not None:
                return name, quote
    except Exception as exc:
        logger.warning("Quick stock lookup failed for %s: %s", code, exc)
    return None, None
