"""M7 Free A-share research intelligence engine, TTL cache, evidence freshness & Pre-ST risk rules.

All external HTTP calls go through M6 `http_client` (HostThrottle + 3-state CircuitBreaker +
proxy-safe Session), with strict per-module isolation and SQLite stale-cache fallback so a single
throttled upstream never degrades other modules or blocks the graph.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
import logging
from typing import Any, Callable

import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import bocha_api_key, searxng_base_url, tavily_api_key
from ..models import Entity, EntityIntelCache, FinancialReport, MarketSnapshot, Theme, ThemeEntity, ThemeLayer
from ..schemas import (
    CrossThemeMembershipOut,
    EntityCrossThemesOut,
    EntityIntelOut,
    ExternalBoardItemOut,
    IntelModuleOut,
)
from .catalog_service import is_broad_hotspot_board, normalize_sector_query
from .data_providers import clean_float, stock_code_to_em_secid, stock_code_to_secucode
from .http_client import (
    DEFAULT_USER_AGENT,
    decode_jsonp_body,
    sanitize_diagnostic_text,
    throttled_get,
    throttled_get_json,
)

logger = logging.getLogger(__name__)

_CN_TZ = timezone(timedelta(hours=8))

# Evidence freshness thresholds (borrowed from Vibe-Trading evidence_models.py)
EVIDENCE_AGING_DAYS = 90
EVIDENCE_STALE_DAYS = 180

# Per-module cache TTLs
INTEL_TTL_MAP: dict[str, timedelta] = {
    "reports": timedelta(hours=24),
    "news": timedelta(hours=2),
    "disclosures": timedelta(hours=12),
    "boards": timedelta(hours=24),
}

# Eastmoney / THS public endpoints (zero API key required)
_EM_REPORT_LIST_URL = "https://reportapi.eastmoney.com/report/list"
_THS_CONSENSUS_URL = "https://basic.10jqka.com.cn/api/stock/profit_forecast/"
_EM_NEWS_URL = "https://search-api-web.eastmoney.com/search/jsonp"
_EM_DATACENTER_URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"
_EM_FFLOW_DAILY_URL = "https://push2his.eastmoney.com/api/qt/stock/fflow/daykline/get"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _cn_today() -> date:
    return datetime.now(_CN_TZ).date()


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _clean_date_str(value: Any) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        return s[:10]
    if len(s) >= 8 and s[:8].isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    return None


def _clean_text(value: Any, max_len: int = 300) -> str | None:
    if not isinstance(value, str):
        return None
    collapsed = " ".join(value.split()).strip()
    if not collapsed:
        return None
    if len(collapsed) > max_len:
        return f"{collapsed[:max_len].rstrip()}…"
    return collapsed


def compute_evidence_freshness(
    published_date: str | None,
    *,
    today: date | None = None,
) -> tuple[str, int | None]:
    """Compute read-time evidence decay label (FRESH / AGING / STALE / UNDATED) and age in days."""
    d_str = _clean_date_str(published_date)
    if not d_str:
        return "UNDATED", None
    try:
        pub = date.fromisoformat(d_str)
    except ValueError:
        return "UNDATED", None

    ref = today or _cn_today()
    age = max(0, (ref - pub).days)
    if age >= EVIDENCE_STALE_DAYS:
        return "STALE", age
    if age >= EVIDENCE_AGING_DAYS:
        return "AGING", age
    return "FRESH", age


# ── Module 1: Broker Research Reports (Eastmoney) + Consensus EPS (THS) ─────


def _parse_em_reports(payload: Any, limit: int = 12) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        return []
    rows = payload.get("data")
    if not isinstance(rows, list):
        return []
    out: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = _clean_text(row.get("title"), max_len=180)
        pub_date = _clean_date_str(row.get("publishDate"))
        if not title and not pub_date:
            continue
        info_code = _clean_text(row.get("infoCode"), max_len=60)
        report_url = f"https://data.eastmoney.com/report/zw_stock.jshtml?infocode={info_code}" if info_code else None
        out.append(
            {
                "title": title or "券商研究报告",
                "brokerage": _clean_text(row.get("orgSName"), 60) or _clean_text(row.get("orgName"), 60) or "券商机构",
                "analyst": _clean_text(row.get("researcher"), 80),
                "publish_date": pub_date,
                "rating": _clean_text(row.get("emRatingName"), 30) or _clean_text(row.get("sRatingName"), 30),
                "eps_this_year": clean_float(row.get("predictThisYearEps"), allow_negative=True, round_digits=2),
                "eps_next_year": clean_float(row.get("predictNextYearEps"), allow_negative=True, round_digits=2),
                "pe_this_year": clean_float(row.get("predictThisYearPe"), allow_negative=False, allow_zero=False, round_digits=1),
                "pe_next_year": clean_float(row.get("predictNextYearPe"), allow_negative=False, allow_zero=False, round_digits=1),
                "url": report_url,
            }
        )
        if len(out) >= limit:
            break
    return out


def _parse_ths_consensus(payload: Any) -> list[dict[str, Any]]:
    rows = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        return []
    out: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        year: str | None = None
        for k in ("year", "fiscal_year", "report_year"):
            val = row.get(k)
            if val is not None and str(val).strip():
                year = str(val).strip()
                break
        eps: float | None = None
        for k in ("eps", "avg_eps", "predict_eps", "forecast_eps"):
            val = clean_float(row.get(k), allow_negative=True, round_digits=2)
            if val is not None:
                eps = val
                break
        if year is None and eps is None:
            continue
        out.append({"fiscal_year": year or "—", "consensus_eps": eps})
    return out


def fetch_reports_and_consensus_live(stock_code: str, *, limit: int = 12) -> tuple[dict[str, Any], str, bool, str | None]:
    """Fetch Eastmoney broker reports + best-effort THS consensus EPS."""
    today = _cn_today()
    begin_str = (today - timedelta(days=730)).strftime("%Y%m%d")
    end_str = today.strftime("%Y%m%d")

    em_error: str | None = None
    reports: list[dict[str, Any]] = []
    try:
        em_payload = throttled_get_json(
            _EM_REPORT_LIST_URL,
            host_key="eastmoney_report",
            operation="em_broker_reports",
            params={
                "code": stock_code,
                "beginTime": begin_str,
                "endTime": end_str,
                "qType": "0",
                "pageSize": str(limit),
                "pageNo": "1",
            },
            headers={"Referer": "https://data.eastmoney.com/"},
            timeout=(5.0, 10.0),
        )
        reports = _parse_em_reports(em_payload, limit=limit)
    except Exception as exc:  # noqa: BLE001
        em_error = sanitize_diagnostic_text(exc, max_length=140)
        logger.warning("Eastmoney report list failed for %s: %s", stock_code, em_error)

    ths_error: str | None = None
    consensus_eps: list[dict[str, Any]] = []
    try:
        ths_payload = throttled_get_json(
            _THS_CONSENSUS_URL,
            host_key="ths",
            operation="ths_consensus_eps",
            params={"code": stock_code},
            headers={"Referer": "https://basic.10jqka.com.cn/"},
            timeout=(5.0, 10.0),
        )
        consensus_eps = _parse_ths_consensus(ths_payload)
    except Exception as exc:  # noqa: BLE001
        ths_error = sanitize_diagnostic_text(exc, max_length=140)
        logger.warning("THS consensus EPS degraded for %s: %s", stock_code, ths_error)

    if em_error and ths_error:
        raise RuntimeError(f"研报与一致预期源均暂不可用（东财: {em_error}；同花顺: {ths_error}）")

    sources: list[str] = []
    if not em_error:
        sources.append("eastmoney_report")
    if not ths_error and consensus_eps:
        sources.append("ths_consensus")

    warnings: list[str] = []
    if em_error:
        warnings.append(f"东财券商研报暂不可用（{em_error}）")
    if ths_error:
        warnings.append("同花顺一致预期暂不可用，仅展示券商研报列表")

    return (
        {
            "reports": reports,
            "consensus_eps": consensus_eps,
        },
        "+".join(sources) if sources else "eastmoney_report",
        bool(warnings),
        "；".join(warnings) if warnings else None,
    )


# ── Module 2: Stock News (Eastmoney with passportWeb degradation check + optional search fallback) ──


def _parse_em_news_articles(articles: list[Any], limit: int) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for raw in articles:
        if not isinstance(raw, dict):
            continue
        title = _clean_text(raw.get("title"), 160)
        if not title:
            continue
        out.append(
            {
                "title": title,
                "url": _clean_text(raw.get("url"), 450),
                "source": _clean_text(raw.get("mediaName"), 60) or "东方财富",
                "published_date": _clean_date_str(raw.get("date")),
                "published_at": _clean_text(raw.get("date"), 32),
                "snippet": _clean_text(raw.get("content"), 240) or "",
            }
        )
        if len(out) >= limit:
            break
    return out


def _fetch_eastmoney_news_once(query: str, limit: int, *, retry_profile: bool = False) -> list[dict[str, Any]]:
    param = json.dumps(
        {
            "uid": "",
            "keyword": query,
            "type": ["cmsArticleWebOld"],
            "client": "web",
            "clientType": "web",
            "param": {
                "cmsArticleWebOld": {
                    "searchScope": "default",
                    "sort": "default",
                    "pageIndex": 1,
                    "pageSize": limit,
                }
            },
        },
        ensure_ascii=False,
    )
    headers = {
        "Referer": "https://so.eastmoney.com/",
        "Accept": "application/json, text/javascript, */*; q=0.01",
    }
    if retry_profile:
        headers["User-Agent"] = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36 Edg/128.0.0.0"
        )
        headers["Accept-Language"] = "zh-CN,zh;q=0.9"

    resp = throttled_get(
        _EM_NEWS_URL,
        host_key="eastmoney_search_retry" if retry_profile else "eastmoney_search",
        operation="em_stock_news",
        params={"cb": "", "param": param, "_": "0"},
        headers=headers,
        timeout=(5.0, 10.0),
    )
    decoded = decode_jsonp_body(resp.text)
    if not isinstance(decoded, dict):
        raise ValueError("Eastmoney news returned non-JSON body")
    result = decoded.get("result")
    if not isinstance(result, dict):
        return []
    articles = result.get("cmsArticleWebOld")
    if not isinstance(articles, list):
        # Detect silent degradation (Eastmoney returns passportWeb instead of cmsArticleWebOld)
        if result:
            raise ValueError(
                f"Eastmoney search degraded (keys={sorted(result.keys())}, missing cmsArticleWebOld)"
            )
        return []
    return _parse_em_news_articles(articles, limit)


def _fetch_optional_search_news_fallback(query: str, limit: int) -> tuple[list[dict[str, Any]], str] | None:
    """Optional multi-engine search fallback activated ONLY when user configured keys in .env."""
    bocha_key = bocha_api_key()
    if bocha_key:
        try:
            resp = requests.post(
                "https://api.bochaai.com/v1/web-search",
                headers={"Authorization": f"Bearer {bocha_key}", "Content-Type": "application/json"},
                json={"query": f"{query} A股 公告 订单 合作", "freshness": "oneMonth", "count": limit},
                timeout=(5.0, 10.0),
            )
            resp.raise_for_status()
            pages = ((resp.json().get("data") or {}).get("webPages") or {}).get("value") or []
            items = [
                {
                    "title": _clean_text(p.get("name"), 160) or "财经资讯",
                    "url": _clean_text(p.get("url"), 450),
                    "source": _clean_text(p.get("siteName"), 60) or "博查搜索",
                    "published_date": _clean_date_str(p.get("datePublished")),
                    "published_at": _clean_text(p.get("datePublished"), 32),
                    "snippet": _clean_text(p.get("snippet"), 240) or "",
                }
                for p in pages[:limit]
                if isinstance(p, dict)
            ]
            if items:
                return items, "bocha_search"
        except Exception as exc:  # noqa: BLE001
            logger.debug("Optional Bocha fallback skipped: %s", sanitize_diagnostic_text(exc))

    tavily_key = tavily_api_key()
    if tavily_key:
        try:
            resp = requests.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": tavily_key,
                    "query": f"{query} 产业链 公告",
                    "max_results": limit,
                    "search_depth": "basic",
                },
                timeout=(5.0, 10.0),
            )
            resp.raise_for_status()
            results = resp.json().get("results") or []
            items = [
                {
                    "title": _clean_text(r.get("title"), 160) or "财经资讯",
                    "url": _clean_text(r.get("url"), 450),
                    "source": "Tavily",
                    "published_date": _clean_date_str(r.get("published_date")),
                    "published_at": _clean_text(r.get("published_date"), 32),
                    "snippet": _clean_text(r.get("content"), 240) or "",
                }
                for r in results[:limit]
                if isinstance(r, dict)
            ]
            if items:
                return items, "tavily_search"
        except Exception as exc:  # noqa: BLE001
            logger.debug("Optional Tavily fallback skipped: %s", sanitize_diagnostic_text(exc))

    searxng = searxng_base_url()
    if searxng:
        try:
            resp = requests.get(
                f"{searxng}/search",
                params={"q": f"{query} 股票 公告", "format": "json"},
                headers={"User-Agent": DEFAULT_USER_AGENT},
                timeout=(5.0, 10.0),
            )
            resp.raise_for_status()
            results = resp.json().get("results") or []
            items = [
                {
                    "title": _clean_text(r.get("title"), 160) or "财经资讯",
                    "url": _clean_text(r.get("url"), 450),
                    "source": _clean_text(r.get("engine"), 40) or "SearXNG",
                    "published_date": _clean_date_str(r.get("publishedDate")),
                    "published_at": _clean_text(r.get("publishedDate"), 32),
                    "snippet": _clean_text(r.get("content"), 240) or "",
                }
                for r in results[:limit]
                if isinstance(r, dict)
            ]
            if items:
                return items, "searxng"
        except Exception as exc:  # noqa: BLE001
            logger.debug("Optional SearXNG fallback skipped: %s", sanitize_diagnostic_text(exc))

    return None


def fetch_stock_news_live(stock_code: str, stock_name: str, *, limit: int = 10) -> tuple[dict[str, Any], str, bool, str | None]:
    """Fetch Eastmoney stock news with passportWeb degradation detection, single retry & optional search fallback."""
    query = stock_code
    first_err: Exception | None = None
    try:
        items = _fetch_eastmoney_news_once(query, limit, retry_profile=False)
        return {"items": items}, "eastmoney_search", False, None
    except ValueError as exc:
        # Silent degradation (e.g. passportWeb) -> retry once with alternate desktop profile
        first_err = exc
        try:
            items = _fetch_eastmoney_news_once(query, limit, retry_profile=True)
            return {"items": items}, "eastmoney_search_retry", False, None
        except Exception as retry_exc:  # noqa: BLE001
            first_err = retry_exc
    except Exception as exc:  # noqa: BLE001
        first_err = exc

    # Optional external search engine fallback if user configured keys
    fb = _fetch_optional_search_news_fallback(f"{stock_name} {stock_code}".strip(), limit)
    if fb is not None:
        items, provider_name = fb
        return (
            {"items": items},
            provider_name,
            True,
            f"东财新闻源暂受限，已自动切换至 {provider_name}",
        )

    raise RuntimeError(f"东财新闻源暂不可用或触发反爬降级（{sanitize_diagnostic_text(first_err, max_length=140)}）")


# ── Module 3: Disclosures (Lockups, Shareholders, Fund Flow, Earnings Preview, Dividends) ──


def _fetch_lockups(stock_code: str) -> dict[str, Any]:
    payload = throttled_get_json(
        _EM_DATACENTER_URL,
        host_key="eastmoney_datacenter",
        operation="em_lockup_expiry",
        params={
            "reportName": "RPT_LIFT_STAGE",
            "columns": (
                "SECURITY_CODE,SECURITY_NAME_ABBR,FREE_DATE,FREE_SHARES_TYPE,"
                "FREE_SHARES,CURRENT_FREE_SHARES,LIFT_MARKET_CAP,FREE_RATIO,TOTAL_RATIO"
            ),
            "filter": f'(SECURITY_CODE="{stock_code}")',
            "sortColumns": "FREE_DATE",
            "sortTypes": "-1",
            "pageNumber": "1",
            "pageSize": "12",
            "source": "WEB",
            "client": "WEB",
        },
        check_datacenter=True,
        timeout=(5.0, 10.0),
    )
    rows = ((payload.get("result") or {}).get("data") or []) if isinstance(payload, dict) else []
    today = _cn_today()
    horizon_90 = today + timedelta(days=90)
    horizon_30 = today + timedelta(days=30)

    records: list[dict[str, Any]] = []
    upcoming_90d: list[dict[str, Any]] = []
    has_large_upcoming_30d = False

    for raw in rows:
        if not isinstance(raw, dict):
            continue
        fdate = _clean_date_str(raw.get("FREE_DATE"))
        if not fdate:
            continue
        cap_wan = clean_float(raw.get("LIFT_MARKET_CAP"), allow_negative=False)
        cap_yi = round(cap_wan / 10000.0, 2) if cap_wan is not None else None
        total_ratio = clean_float(raw.get("TOTAL_RATIO"), allow_negative=False, round_digits=4)
        total_ratio_pct = round(total_ratio * 100.0, 2) if total_ratio is not None else None
        free_shares_wan = clean_float(raw.get("CURRENT_FREE_SHARES"), allow_negative=False, round_digits=2)
        rec = {
            "free_date": fdate,
            "share_type": _clean_text(raw.get("FREE_SHARES_TYPE"), 60) or "限售股份",
            "free_shares_wan": free_shares_wan,
            "lift_market_cap_yi": cap_yi,
            "total_ratio_pct": total_ratio_pct,
        }
        records.append(rec)
        try:
            dt = date.fromisoformat(fdate)
            if today <= dt <= horizon_90:
                upcoming_90d.append(rec)
                if dt <= horizon_30 and (
                    (total_ratio_pct is not None and total_ratio_pct >= 3.0)
                    or (cap_yi is not None and cap_yi >= 5.0)
                ):
                    has_large_upcoming_30d = True
        except ValueError:
            pass

    upcoming_90d.sort(key=lambda r: r["free_date"])
    return {
        "records": records[:8],
        "upcoming_90d": upcoming_90d,
        "has_large_upcoming_30d": has_large_upcoming_30d,
    }


def _fetch_shareholders(stock_code: str) -> dict[str, Any]:
    secucode = stock_code_to_secucode(stock_code)
    payload = throttled_get_json(
        _EM_DATACENTER_URL,
        host_key="eastmoney_datacenter",
        operation="em_shareholder_count",
        params={
            "reportName": "RPT_HOLDERNUM_DET",
            "columns": "SECUCODE,END_DATE,HOLDER_NUM,HOLDER_NUM_CHANGE,HOLDER_NUM_RATIO",
            "filter": f'(SECUCODE="{secucode}")',
            "sortColumns": "END_DATE",
            "sortTypes": "-1",
            "pageNumber": "1",
            "pageSize": "9",
            "source": "WEB",
            "client": "WEB",
        },
        check_datacenter=True,
        timeout=(5.0, 10.0),
    )
    rows = ((payload.get("result") or {}).get("data") or []) if isinstance(payload, dict) else []
    periods: list[dict[str, Any]] = []
    for raw in rows:
        if not isinstance(raw, dict):
            continue
        end_d = _clean_date_str(raw.get("END_DATE"))
        num = clean_float(raw.get("HOLDER_NUM"), allow_negative=False, round_digits=0)
        if not end_d and num is None:
            continue
        periods.append(
            {
                "end_date": end_d,
                "holder_count": int(num) if num is not None else None,
                "change_pct": clean_float(raw.get("HOLDER_NUM_RATIO"), allow_negative=True, round_digits=2),
                "avg_hold_amount_wan": None,
            }
        )

    # Best-effort join AVG_MARKET_CAP on newest row
    if periods:
        try:
            latest_payload = throttled_get_json(
                _EM_DATACENTER_URL,
                host_key="eastmoney_datacenter",
                operation="em_shareholder_latest",
                params={
                    "reportName": "RPT_HOLDERNUMLATEST",
                    "columns": "SECUCODE,END_DATE,AVG_MARKET_CAP",
                    "filter": f'(SECUCODE="{secucode}")',
                    "sortColumns": "END_DATE",
                    "sortTypes": "-1",
                    "pageNumber": "1",
                    "pageSize": "1",
                    "source": "WEB",
                    "client": "WEB",
                },
                check_datacenter=True,
                timeout=(4.0, 8.0),
            )
            lrows = ((latest_payload.get("result") or {}).get("data") or []) if isinstance(latest_payload, dict) else []
            if lrows and isinstance(lrows[0], dict):
                avg_yuan = clean_float(lrows[0].get("AVG_MARKET_CAP"), allow_negative=False)
                if avg_yuan is not None:
                    periods[0]["avg_hold_amount_wan"] = round(avg_yuan / 10000.0, 2)
        except Exception as exc:  # noqa: BLE001
            logger.debug("Optional shareholder latest avg holding skipped for %s: %s", stock_code, exc)

    return {"periods": periods[:8]}


def _fetch_fund_flow(stock_code: str, days: int = 10) -> dict[str, Any]:
    secid = stock_code_to_em_secid(stock_code)
    payload = throttled_get_json(
        _EM_FFLOW_DAILY_URL,
        host_key="eastmoney_push2",
        operation="em_fund_flow",
        params={
            "secid": secid,
            "fields1": "f1,f2,f3,f7",
            "fields2": "f51,f52,f53,f54,f55,f56",
            "klt": "101",
            "lmt": "0",
        },
        timeout=(5.0, 10.0),
    )
    data = payload.get("data") if isinstance(payload, dict) else None
    klines = data.get("klines") if isinstance(data, dict) else None
    rows: list[dict[str, Any]] = []
    if isinstance(klines, list):
        for raw in klines[-days:]:
            if not isinstance(raw, str):
                continue
            parts = raw.split(",")
            if len(parts) < 6:
                continue
            main_yuan = clean_float(parts[1], allow_negative=True)
            super_yuan = clean_float(parts[5], allow_negative=True)
            large_yuan = clean_float(parts[4], allow_negative=True)
            rows.append(
                {
                    "date": parts[0].strip(),
                    "main_yi": round(main_yuan / 1e8, 2) if main_yuan is not None else None,
                    "super_large_yi": round(super_yuan / 1e8, 2) if super_yuan is not None else None,
                    "large_yi": round(large_yuan / 1e8, 2) if large_yuan is not None else None,
                }
            )

    main_vals = [r["main_yi"] for r in rows if r["main_yi"] is not None]
    sum_5d = round(sum(main_vals[-5:]), 2) if main_vals else None
    sum_10d = round(sum(main_vals), 2) if main_vals else None
    latest_main = main_vals[-1] if main_vals else None
    return {
        "rows": rows,
        "latest_main_yi": latest_main,
        "sum_5d_main_yi": sum_5d,
        "sum_10d_main_yi": sum_10d,
    }


def _fetch_earnings_preview(stock_code: str) -> dict[str, Any]:
    forecasts: list[dict[str, Any]] = []
    try:
        payload = throttled_get_json(
            _EM_DATACENTER_URL,
            host_key="eastmoney_datacenter",
            operation="em_earnings_forecast",
            params={
                "reportName": "RPT_PUBLIC_OP_NEWPREDICT",
                "columns": "SECURITY_CODE,REPORT_DATE,PREDICT_TYPE,PREDICT_CONTENT,ADD_AMP_LOWER,ADD_AMP_UPPER,NOTICE_DATE",
                "filter": f'(SECURITY_CODE="{stock_code}")',
                "sortColumns": "REPORT_DATE,NOTICE_DATE",
                "sortTypes": "-1,-1",
                "pageNumber": "1",
                "pageSize": "3",
                "source": "WEB",
                "client": "WEB",
            },
            check_datacenter=True,
            timeout=(5.0, 10.0),
        )
        rows = ((payload.get("result") or {}).get("data") or []) if isinstance(payload, dict) else []
        for r in rows:
            if not isinstance(r, dict):
                continue
            forecasts.append(
                {
                    "kind": "业绩预告",
                    "report_date": _clean_date_str(r.get("REPORT_DATE")),
                    "notice_date": _clean_date_str(r.get("NOTICE_DATE")),
                    "predict_type": _clean_text(r.get("PREDICT_TYPE"), 40),
                    "change_lower_pct": clean_float(r.get("ADD_AMP_LOWER"), allow_negative=True, round_digits=1),
                    "change_upper_pct": clean_float(r.get("ADD_AMP_UPPER"), allow_negative=True, round_digits=1),
                    "summary": _clean_text(r.get("PREDICT_CONTENT"), 200) or "",
                }
            )
    except Exception as exc:  # noqa: BLE001
        logger.debug("Earnings forecast fetch skipped for %s: %s", stock_code, exc)

    express: list[dict[str, Any]] = []
    try:
        payload = throttled_get_json(
            _EM_DATACENTER_URL,
            host_key="eastmoney_datacenter",
            operation="em_earnings_express",
            params={
                "reportName": "RPT_FCI_PERFORMANCEE",
                "columns": "SECURITY_CODE,REPORT_DATE,TOTAL_OPERATE_INCOME,PARENT_NETPROFIT,YSTZ,JLRTBZCL,UPDATE_DATE",
                "filter": f'(SECURITY_CODE="{stock_code}")',
                "sortColumns": "REPORT_DATE",
                "sortTypes": "-1",
                "pageNumber": "1",
                "pageSize": "2",
                "source": "WEB",
                "client": "WEB",
            },
            check_datacenter=True,
            timeout=(5.0, 10.0),
        )
        rows = ((payload.get("result") or {}).get("data") or []) if isinstance(payload, dict) else []
        for r in rows:
            if not isinstance(r, dict):
                continue
            rev_yuan = clean_float(r.get("TOTAL_OPERATE_INCOME"), allow_negative=False)
            np_yuan = clean_float(r.get("PARENT_NETPROFIT"), allow_negative=True)
            express.append(
                {
                    "kind": "业绩快报",
                    "report_date": _clean_date_str(r.get("REPORT_DATE")),
                    "notice_date": _clean_date_str(r.get("UPDATE_DATE")),
                    "revenue_yi": round(rev_yuan / 1e8, 2) if rev_yuan is not None else None,
                    "revenue_yoy_pct": clean_float(r.get("YSTZ"), allow_negative=True, round_digits=1),
                    "net_profit_yi": round(np_yuan / 1e8, 2) if np_yuan is not None else None,
                    "net_profit_yoy_pct": clean_float(r.get("JLRTBZCL"), allow_negative=True, round_digits=1),
                }
            )
    except Exception as exc:  # noqa: BLE001
        logger.debug("Earnings express fetch skipped for %s: %s", stock_code, exc)

    return {"forecasts": forecasts, "express": express}


def _fetch_dividends(stock_code: str) -> dict[str, Any]:
    payload = throttled_get_json(
        _EM_DATACENTER_URL,
        host_key="eastmoney_datacenter",
        operation="em_dividends",
        params={
            "reportName": "RPT_SHAREBONUS_DET",
            "columns": "SECURITY_CODE,REPORT_DATE,IMPL_PLAN_PROFILE,EX_DIVIDEND_DATE,ASSIGN_PROGRESS",
            "filter": f'(SECURITY_CODE="{stock_code}")',
            "sortColumns": "REPORT_DATE",
            "sortTypes": "-1",
            "pageNumber": "1",
            "pageSize": "4",
            "source": "WEB",
            "client": "WEB",
        },
        check_datacenter=True,
        timeout=(5.0, 10.0),
    )
    rows = ((payload.get("result") or {}).get("data") or []) if isinstance(payload, dict) else []
    plans: list[dict[str, Any]] = []
    seen: set[tuple[str | None, str | None]] = set()
    for r in rows:
        if not isinstance(r, dict):
            continue
        rdate = _clean_date_str(r.get("REPORT_DATE"))
        plan_text = _clean_text(r.get("IMPL_PLAN_PROFILE"), 120)
        if not plan_text or (rdate, plan_text) in seen:
            continue
        seen.add((rdate, plan_text))
        plans.append(
            {
                "report_date": rdate,
                "plan_text": plan_text,
                "ex_dividend_date": _clean_date_str(r.get("EX_DIVIDEND_DATE")),
                "progress": _clean_text(r.get("ASSIGN_PROGRESS"), 40),
            }
        )
    return {"plans": plans[:3]}


def fetch_disclosures_live(stock_code: str) -> tuple[dict[str, Any], str, bool, str | None]:
    """Fetch lockups, shareholders, fund flow, earnings preview & dividends with per-subcard isolation."""
    sub_fetchers: dict[str, Callable[[str], dict[str, Any]]] = {
        "lockups": _fetch_lockups,
        "shareholders": _fetch_shareholders,
        "fund_flow": _fetch_fund_flow,
        "earnings_preview": _fetch_earnings_preview,
        "dividends": _fetch_dividends,
    }
    data: dict[str, Any] = {}
    sub_errors: dict[str, str] = {}
    succeeded = 0

    for key, fn in sub_fetchers.items():
        try:
            data[key] = fn(stock_code)
            succeeded += 1
        except Exception as exc:  # noqa: BLE001
            err = sanitize_diagnostic_text(exc, max_length=120)
            sub_errors[key] = err
            data[key] = None
            logger.debug("Disclosure sub-module %s failed for %s: %s", key, stock_code, err)

    if succeeded == 0:
        raise RuntimeError(f"东财披露与资金面源全部暂不可用（{next(iter(sub_errors.values()), 'network error')}）")

    data["sub_errors"] = sub_errors
    warning = (
        f"部分披露项暂未获取：{', '.join(sub_errors.keys())}" if sub_errors else None
    )
    return data, "eastmoney_datacenter+push2", bool(sub_errors), warning


# ── Module 4: Deterministic A-Share Pre-ST Delisting Risk Screener ──────────


def _classify_a_share_board(stock_code: str) -> tuple[str, str, float, float, bool]:
    """Return (board_code, board_label, rev_redline_yi, mv_redline_yi, has_rd_exemption)."""
    code = stock_code.strip()
    if code.startswith(("4", "8", "92")):
        return "BSE", "北交所", 0.0, 0.0, False
    if code.startswith("30"):
        return "CHINEXT", "创业板", 1.0, 3.0, True
    if code.startswith("688"):
        return "STAR", "科创板", 1.0, 3.0, True
    return "MAIN", "主板", 3.0, 5.0, False


def evaluate_pre_st_risk(db: Session, entity: Entity) -> IntelModuleOut:
    """Pure deterministic A-share Pre-ST redline screener using local DB financials & snapshots."""
    code = (entity.stock_code or "").strip()
    if entity.entity_type != "A_SHARE" or len(code) != 6:
        return IntelModuleOut(
            status="NOT_APPLICABLE",
            source="local_rules",
            warning="仅适用于沪深 A 股标的",
            data={"risk_level": "NOT_APPLICABLE", "board": "NON_A_SHARE", "checks": []},
        )

    board_code, board_label, rev_threshold, mv_threshold, has_rd_exempt = _classify_a_share_board(code)
    if board_code == "BSE":
        return IntelModuleOut(
            status="NOT_APPLICABLE",
            source="local_rules",
            warning="北交所风险警示与退市阈值与沪深主板/双创不同，本规则引擎不适用",
            data={
                "risk_level": "NOT_APPLICABLE",
                "board": board_label,
                "confidence": "N/A",
                "checks": [],
            },
        )

    latest_snap = db.scalar(
        select(MarketSnapshot)
        .where(MarketSnapshot.entity_id == entity.id)
        .order_by(MarketSnapshot.trade_date.desc())
        .limit(1)
    )
    latest_annual = db.scalar(
        select(FinancialReport)
        .where(FinancialReport.entity_id == entity.id, FinancialReport.period_type == "ANNUAL")
        .order_by(FinancialReport.report_period.desc())
        .limit(1)
    )

    name_upper = (entity.name or "").upper()
    already_st = name_upper.startswith(("*ST", "ST", "退市"))

    if latest_annual is None and latest_snap is None and not already_st:
        return IntelModuleOut(
            status="PARTIAL",
            source="local_rules",
            warning="本地尚无该标的财报与行情快照，请先同步财报与行情后再评估风险红线",
            data={
                "risk_level": "INSUFFICIENT_DATA",
                "board": board_label,
                "confidence": "LOW",
                "already_st": False,
                "checks": [],
                "missing_notes": ["缺少年度财报", "缺少最新行情快照"],
            },
        )

    checks: list[dict[str, Any]] = []
    missing_notes: list[str] = [
        "本地轻量财报未单列扣非净利润与审计意见，高敏感标的请结合年报原文复核",
    ]
    levels: list[str] = []

    if already_st:
        levels.append("HIGH")
        checks.append(
            {
                "rule": "M0 现行风险警示",
                "level": "HIGH",
                "detail": f"当前证券简称「{entity.name}」已处于风险警示/退市警示状态，需严盯净资产与审计意见",
            }
        )

    # R1: Revenue + Net Profit combined redline
    if latest_annual is not None and latest_annual.revenue is not None and latest_annual.net_profit is not None:
        rev = latest_annual.revenue
        np_val = latest_annual.net_profit
        if np_val < 0 and rev < rev_threshold:
            r1_level = "HIGH"
            r1_detail = (
                f"{latest_annual.report_period} 归母净利 {np_val:.2f}亿 且营收 {rev:.2f}亿 < {board_label}红线 {rev_threshold:.0f}亿"
            )
        elif np_val < 0 or rev < rev_threshold * 1.2:
            r1_level = "MEDIUM"
            r1_detail = (
                f"{latest_annual.report_period} 归母净利 {np_val:.2f}亿，营收 {rev:.2f}亿（{board_label}红线 {rev_threshold:.0f}亿，需关注扣非口径）"
            )
        else:
            r1_level = "LOW"
            r1_detail = (
                f"{latest_annual.report_period} 归母净利 {np_val:.2f}亿、营收 {rev:.2f}亿，显著高于 {board_label} {rev_threshold:.0f}亿红线"
            )
        levels.append(r1_level)
        checks.append({"rule": "R1 营收+利润红线", "level": r1_level, "detail": r1_detail})
    else:
        missing_notes.append("缺少完整年度营收/归母净利，请先同步财报")
        checks.append(
            {
                "rule": "R1 营收+利润红线",
                "level": "UNKNOWN",
                "detail": "尚未同步年度财报，无法判定营收利润组合红线",
            }
        )

    # R2: Face value (1 CNY) & market cap redline
    if latest_snap is not None and (latest_snap.close_price is not None or latest_snap.total_mv is not None):
        px = latest_snap.close_price
        mv = latest_snap.total_mv
        if (px is not None and px < 1.0) or (mv is not None and mv < mv_threshold):
            r2_level = "HIGH"
            r2_detail = f"最新价 {px} 元 / 总市值 {mv} 亿，已触及 1 元面值或 {board_label} {mv_threshold:.0f} 亿市值退市线"
        elif (px is not None and px < 1.5) or (mv is not None and mv < mv_threshold * 1.5):
            r2_level = "MEDIUM"
            r2_detail = f"最新价 {px} 元 / 总市值 {mv} 亿，接近面值或 {board_label} {mv_threshold:.0f} 亿市值安全垫"
        else:
            r2_level = "LOW"
            r2_detail = f"最新价 {px} 元、总市值 {mv} 亿，远离 1 元面值及 {board_label} {mv_threshold:.0f} 亿市值红线"
        levels.append(r2_level)
        checks.append({"rule": "R2 交易面值与市值红线", "level": r2_level, "detail": r2_detail})
    else:
        missing_notes.append("缺少最新行情快照")

    # R3: R&D exemption note for ChiNext / STAR
    if has_rd_exempt and latest_annual is not None and latest_annual.rd_ratio is not None:
        rd_note = (
            f"{latest_annual.report_period} 研发费用率 {latest_annual.rd_ratio:.2f}%（≥5% 符合双创分红研发豁免参考条件）"
            if latest_annual.rd_ratio >= 5.0
            else f"{latest_annual.report_period} 研发费用率 {latest_annual.rd_ratio:.2f}%"
        )
        checks.append({"rule": "R3 双创研发豁免参考", "level": "INFO", "detail": rd_note})

    if not levels:
        overall = "INSUFFICIENT_DATA"
        confidence = "LOW"
    elif "HIGH" in levels:
        overall = "HIGH"
        confidence = "MEDIUM" if latest_annual is not None else "LOW"
    elif "MEDIUM" in levels:
        overall = "MEDIUM"
        confidence = "MEDIUM"
    else:
        overall = "LOW"
        confidence = "MEDIUM" if latest_annual is not None else "LOW"

    return IntelModuleOut(
        status="OK" if overall != "INSUFFICIENT_DATA" else "PARTIAL",
        source="local_rules",
        fetched_at=_utcnow(),
        warning="本排雷基于本地归母财报与交易快照，未含扣非净利润与审计意见，置信度封顶为「中」",
        data={
            "risk_level": overall,
            "board": board_label,
            "confidence": confidence,
            "already_st": already_st,
            "basis_period": latest_annual.report_period if latest_annual else None,
            "checks": checks,
            "missing_notes": missing_notes,
        },
    )


# ── Unified TTL Cache Orchestrator & Cached Graph Risk Badges ───────────────


def get_or_fetch_intel_module(
    db: Session,
    *,
    stock_code: str,
    intel_type: str,
    live_fetcher: Callable[[], tuple[dict[str, Any], str, bool, str | None]],
    force_refresh: bool = False,
) -> IntelModuleOut:
    """Serve fresh SQLite TTL cache, or fetch live and gracefully fall back to stale cache on failure."""
    now = _utcnow()
    cached = db.scalar(
        select(EntityIntelCache).where(
            EntityIntelCache.stock_code == stock_code,
            EntityIntelCache.intel_type == intel_type,
        )
    )

    if cached is not None and not force_refresh:
        exp = _ensure_utc(cached.expires_at)
        if exp is not None and exp > now:
            try:
                payload = json.loads(cached.payload_json)
            except json.JSONDecodeError:
                payload = {}
            return IntelModuleOut(
                status="PARTIAL" if cached.is_partial else "OK",
                source=cached.data_source,
                from_cache=True,
                is_stale=False,
                fetched_at=_ensure_utc(cached.fetched_at),
                data=payload if isinstance(payload, dict) else {},
            )

    try:
        payload, source, is_partial, warning = live_fetcher()
        ttl = INTEL_TTL_MAP.get(intel_type, timedelta(hours=6))
        expires_at = now + ttl
        serialized = json.dumps(payload, ensure_ascii=False)
        if cached is None:
            cached = EntityIntelCache(
                stock_code=stock_code,
                intel_type=intel_type,
                payload_json=serialized,
                data_source=source,
                is_partial=is_partial,
                fetched_at=now,
                expires_at=expires_at,
                updated_at=now,
            )
            db.add(cached)
        else:
            cached.payload_json = serialized
            cached.data_source = source
            cached.is_partial = is_partial
            cached.fetched_at = now
            cached.expires_at = expires_at
            cached.updated_at = now
        db.commit()

        return IntelModuleOut(
            status="PARTIAL" if is_partial else "OK",
            source=source,
            from_cache=False,
            is_stale=False,
            fetched_at=now,
            warning=warning,
            data=payload,
        )
    except Exception as exc:  # noqa: BLE001
        err_text = sanitize_diagnostic_text(exc, max_length=180)
        if cached is not None:
            try:
                stale_payload = json.loads(cached.payload_json)
            except json.JSONDecodeError:
                stale_payload = {}
            return IntelModuleOut(
                status="STALE_CACHE",
                source=cached.data_source,
                from_cache=True,
                is_stale=True,
                fetched_at=_ensure_utc(cached.fetched_at),
                warning=f"实时源暂不可用，已回退展示历史缓存（{err_text}）",
                data=stale_payload if isinstance(stale_payload, dict) else {},
            )
        return IntelModuleOut(
            status="UNAVAILABLE",
            source="",
            from_cache=False,
            is_stale=False,
            fetched_at=None,
            warning=err_text or "上游情报源暂不可用，请稍后重试",
            data={},
        )


def fetch_entity_intel(
    db: Session,
    entity: Entity,
    *,
    requested_types: set[str],
    force_refresh: bool = False,
) -> EntityIntelOut:
    """Aggregate requested intel modules for an A-share entity with full fault isolation."""
    code = (entity.stock_code or "").strip()
    out = EntityIntelOut(entity_id=entity.id, stock_code=code, name=entity.name)

    if entity.entity_type != "A_SHARE" or len(code) != 6:
        na = IntelModuleOut(status="NOT_APPLICABLE", warning="仅支持 6 位 A 股代码情报检索")
        if "reports" in requested_types:
            out.reports = na
        if "news" in requested_types:
            out.news = na
        if "disclosures" in requested_types:
            out.disclosures = na
        if "pre_st" in requested_types:
            out.pre_st = na
        return out

    if "reports" in requested_types:
        out.reports = get_or_fetch_intel_module(
            db,
            stock_code=code,
            intel_type="reports",
            live_fetcher=lambda: fetch_reports_and_consensus_live(code),
            force_refresh=force_refresh,
        )

    if "news" in requested_types:
        out.news = get_or_fetch_intel_module(
            db,
            stock_code=code,
            intel_type="news",
            live_fetcher=lambda: fetch_stock_news_live(code, entity.name),
            force_refresh=force_refresh,
        )

    if "disclosures" in requested_types:
        disc = get_or_fetch_intel_module(
            db,
            stock_code=code,
            intel_type="disclosures",
            live_fetcher=lambda: fetch_disclosures_live(code),
            force_refresh=force_refresh,
        )
        out.disclosures = disc
        # Best-effort persist latest main net inflow back onto latest MarketSnapshot for M9 heatmap
        ff = disc.data.get("fund_flow") if isinstance(disc.data, dict) else None
        latest_main = ff.get("latest_main_yi") if isinstance(ff, dict) else None
        if latest_main is not None:
            latest_snap = db.scalar(
                select(MarketSnapshot)
                .where(MarketSnapshot.entity_id == entity.id)
                .order_by(MarketSnapshot.trade_date.desc())
                .limit(1)
            )
            if latest_snap is not None and latest_snap.main_net_inflow != latest_main:
                latest_snap.main_net_inflow = clean_float(latest_main, allow_negative=True, round_digits=2)
                db.commit()

    if "pre_st" in requested_types:
        out.pre_st = evaluate_pre_st_risk(db, entity)

    return out


def compute_cached_risk_badges(
    db: Session,
    entities: list[Entity],
    market_map: dict[int, MarketSnapshot],
) -> dict[int, tuple[str, str | None]]:
    """Zero-network DB-only risk badge map {entity_id: (risk_badge, tip)} for graph nodes."""
    a_shares = [e for e in entities if e.entity_type == "A_SHARE" and e.stock_code]
    if not a_shares:
        return {}

    codes = [e.stock_code for e in a_shares if e.stock_code]
    ent_ids = [e.id for e in a_shares]

    # Latest annual financial report per entity
    annual_rows = db.scalars(
        select(FinancialReport)
        .where(FinancialReport.entity_id.in_(ent_ids), FinancialReport.period_type == "ANNUAL")
        .order_by(FinancialReport.entity_id, FinancialReport.report_period.desc())
    ).all()
    latest_annual: dict[int, FinancialReport] = {}
    for row in annual_rows:
        if row.entity_id not in latest_annual:
            latest_annual[row.entity_id] = row

    # Cached disclosures (zero network)
    disc_rows = db.scalars(
        select(EntityIntelCache).where(
            EntityIntelCache.stock_code.in_(codes),
            EntityIntelCache.intel_type == "disclosures",
        )
    ).all()
    disc_by_code: dict[str, dict[str, Any]] = {}
    for row in disc_rows:
        try:
            parsed = json.loads(row.payload_json)
            if isinstance(parsed, dict):
                disc_by_code[row.stock_code] = parsed
        except json.JSONDecodeError:
            pass

    badges: dict[int, tuple[str, str | None]] = {}
    for ent in a_shares:
        code = ent.stock_code or ""
        board_code, board_label, rev_redline, mv_redline, _ = _classify_a_share_board(code)
        if board_code != "BSE":
            name_up = (ent.name or "").upper()
            if name_up.startswith(("*ST", "ST", "退市")):
                badges[ent.id] = ("PRE_ST_HIGH", f"现行风险警示标的（{ent.name}）")
                continue
            ann = latest_annual.get(ent.id)
            if (
                ann is not None
                and ann.net_profit is not None
                and ann.revenue is not None
                and ann.net_profit < 0
                and ann.revenue < rev_redline
            ):
                badges[ent.id] = (
                    "PRE_ST_HIGH",
                    f"Pre-ST 预警：{ann.report_period} 亏损且营收低于{board_label}{rev_redline:.0f}亿红线",
                )
                continue
            snap = market_map.get(ent.id)
            if snap is not None and (
                (snap.close_price is not None and snap.close_price < 1.0)
                or (snap.total_mv is not None and snap.total_mv < mv_redline)
            ):
                badges[ent.id] = ("PRE_ST_HIGH", f"Pre-ST 预警：触及面值或{board_label}{mv_redline:.0f}亿市值红线")
                continue

        disc = disc_by_code.get(code)
        lockups = disc.get("lockups") if isinstance(disc, dict) else None
        if isinstance(lockups, dict) and lockups.get("has_large_upcoming_30d"):
            badges[ent.id] = ("LOCKUP_SOON", "未来 30 天内存在较大规模限售解禁（点击抽屉「研报与披露」查看）")

    return badges


def _fetch_external_boards_live(stock_code: str) -> tuple[dict[str, Any], str, bool, str | None]:
    """Fetch Eastmoney industry + concept boards (slist spt=3) and filter out noisy broad boards."""
    secid = stock_code_to_em_secid(stock_code)
    payload = throttled_get_json(
        "https://push2.eastmoney.com/api/qt/slist/get",
        host_key="eastmoney_push2",
        operation="em_stock_boards_spt3",
        params={
            "secid": secid,
            "spt": "3",
            "pi": "0",
            "pz": "80",
            "fields": "f12,f13,f14,f3",
            "fltt": "2",
            "po": "1",
        },
        timeout=(5.0, 8.0),
    )
    data = payload.get("data") if isinstance(payload, dict) else None
    diff = data.get("diff") if isinstance(data, dict) else None
    rows = list(diff.values()) if isinstance(diff, dict) else (diff if isinstance(diff, list) else [])

    boards: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        bcode = str(row.get("f12") or "").strip()
        bname = str(row.get("f14") or "").strip()
        if not bcode or not bname or bname == "-" or bname in seen:
            continue
        if is_broad_hotspot_board(bname):
            continue
        seen.add(bname)
        boards.append(
            {
                "board_code": bcode,
                "board_name": bname,
                "change_pct": clean_float(row.get("f3"), allow_negative=True, round_digits=2),
            }
        )
    return {"boards": boards[:24]}, "eastmoney_push2", False, None


def fetch_entity_cross_themes(
    db: Session,
    entity: Entity,
    *,
    include_external: bool = False,
    force_refresh: bool = False,
) -> EntityCrossThemesOut:
    """Return all local themes containing ``entity`` + optional cached Eastmoney spt=3 concept boards."""
    rows = db.execute(
        select(ThemeEntity, Theme, ThemeLayer)
        .join(Theme, Theme.id == ThemeEntity.theme_id)
        .join(ThemeLayer, ThemeLayer.id == ThemeEntity.layer_id)
        .where(ThemeEntity.entity_id == entity.id)
        .order_by(Theme.id.asc())
    ).all()

    local_themes = [
        CrossThemeMembershipOut(
            theme_slug=th.slug,
            theme_name=th.name,
            source_type=th.source_type or "CURATED",
            layer_code=ly.code,
            sub_segment=te.sub_segment,
            status_tier=te.status_tier,
            relation_tier=te.relation_tier,
        )
        for te, th, ly in rows
    ]

    if not include_external:
        return EntityCrossThemesOut(
            entity_id=entity.id,
            stock_code=entity.stock_code,
            name=entity.name,
            local_themes=local_themes,
            external_status="SKIPPED",
        )

    code = (entity.stock_code or "").strip()
    if entity.entity_type != "A_SHARE" or len(code) != 6:
        return EntityCrossThemesOut(
            entity_id=entity.id,
            stock_code=entity.stock_code,
            name=entity.name,
            local_themes=local_themes,
            external_status="NOT_APPLICABLE",
            external_warning="非 A 股实体无外部概念板块反查",
        )

    mod = get_or_fetch_intel_module(
        db,
        stock_code=code,
        intel_type="boards",
        live_fetcher=lambda: _fetch_external_boards_live(code),
        force_refresh=force_refresh,
    )

    all_themes = list(db.scalars(select(Theme)).all())
    slug_by_norm = {normalize_sector_query(t.name): t.slug for t in all_themes}

    raw_boards = mod.data.get("boards") if isinstance(mod.data, dict) else []
    ext_boards: list[ExternalBoardItemOut] = []
    if isinstance(raw_boards, list):
        for b in raw_boards:
            if not isinstance(b, dict):
                continue
            bname = str(b.get("board_name") or "").strip()
            norm_b = normalize_sector_query(bname)
            matched_slug = slug_by_norm.get(norm_b)
            if not matched_slug and len(norm_b) >= 2:
                for tn, slug in slug_by_norm.items():
                    if len(tn) >= 2 and (tn in norm_b or norm_b in tn):
                        matched_slug = slug
                        break
            ext_boards.append(
                ExternalBoardItemOut(
                    board_code=str(b.get("board_code") or ""),
                    board_name=bname,
                    change_pct=b.get("change_pct"),
                    existing_theme_slug=matched_slug,
                )
            )

    ext_status = mod.status if mod.status in {"OK", "STALE_CACHE", "UNAVAILABLE", "NOT_APPLICABLE"} else "OK"
    return EntityCrossThemesOut(
        entity_id=entity.id,
        stock_code=entity.stock_code,
        name=entity.name,
        local_themes=local_themes,
        external_boards=ext_boards,
        external_status=ext_status,  # type: ignore[arg-type]
        external_from_cache=mod.from_cache,
        external_warning=mod.warning,
    )
