"""Standard concept & industry board fallback discovery/constituent builder.

When the primary supply-chain tree catalog (`jys-chain`) does not yet index an emerging A-share
concept (such as `DeepSeek概念`), this fallback:
1. Queries Eastmoney's stable `datacenter-web` `RPT_F10_CORETHEME_BOARDTYPE` endpoint to resolve
   `NEW_BOARD_CODE` and dated `SELECTED_BOARD_REASON` public disclosures per stock.
2. Enriches real Shenwan-style industries in one batch via `RPT_F10_BASIC_ORGINFO` (`EM2016`),
   preventing chip/semiconductor leaders from being misclassified into software/cloud buckets.
3. Accurately distinguishes:
   - True equity/LP investment (`EQUITY`, e.g. 间接投资/投资合伙企业/联营企业持股) — never triggered by
     operating `控股子公司`!
   - Direct customer/supplier relationships (`DIRECT` / `DIRECT_SUPPLY`) vs indirect relay supply
     (`INDIRECT` / `INDIRECT_SUPPLY`) vs commercial ecosystem integration (`ECOSYSTEM`).
   - Pure internal office deployment (`ELASTIC`, e.g. 内部部署用于辅助办公) — never triggered when
     the disclosure also mentions external customer/commercial products (`为客户/面向/推出/产品`)!
4. Extracts authentic disclosure dates & source types (`ANNOUNCEMENT` / `HUDONGYI`) from the
   disclosure text so M7 evidence freshness decay reflects reality rather than today's date.
5. Reuses batched Tencent live quotes both for relevance+liquidity ranking and post-create quote
   persistence (eliminating redundant 25s Eastmoney spot timeouts).
"""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta, timezone
import logging
import re
import threading
from typing import Any, Callable

import requests

from .data_providers import MarketQuoteRecord, TencentQuoteMarketProvider, clean_float, normalize_stock_name
from .http_client import throttled_get_json

logger = logging.getLogger(__name__)

EM_BOARD_CODE_PREFIX = "em:"
_EM_DATACENTER_URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"
_EM_CLIST_URL = "https://push2.eastmoney.com/api/qt/clist/get"
_A_SHARE_CODE_RE = re.compile(r"^(00|30|60|68|43|83|87|88|92)\d{4}$")
_SUFFIX_STRIP_RE = re.compile(r"(概念股|产业链|产业|概念|板块|主题|行业)+$")
_ROMAN_SUFFIX_RE = re.compile(r"[ⅠⅡⅢⅣ]+$")

_BOARD_CACHE_LOCK = threading.Lock()
_BOARD_CACHE_ITEMS: list[dict[str, str]] = []
_BOARD_CACHE_EXPIRES_AT: datetime | None = None
_BOARD_CACHE_TTL = timedelta(hours=6)

_MAX_CONSOLIDATED_SEGMENTS = 8
_HARD_MAX_CONSTITUENTS = 180

# Exact explicit date (`2026年3月26日`) and periodic report mentions (`2025年半年报`)
_EXPLICIT_DATE_RE = re.compile(r"(20\d{2})年(\d{1,2})月(\d{1,2})日")
_PERIODIC_REPORT_RE = re.compile(r"(20\d{2})年(一季报|半年报|中报|三季报|年报)")

# Equity investment signals (explicitly excludes operating "控股子公司/全资子公司/控股孙公司"!)
_EQUITY_INVEST_RE = re.compile(
    r"(?:间接投资|直接投资|参股|投资合伙企业|私募基金投资|股权投资|联营企业.{0,16}?持股|持有.{1,24}?(?:股权|股份))"
)
_INDIRECT_SUPPLY_RE = re.compile(
    r"(?:提供.{0,20}?(?:光模块|交换机|芯片|部件|器件|设备|产品|服务)|给.{1,20}?(?:提供|供应|供货))"
)
_DIRECT_SUPPLY_RE = re.compile(
    r"(?:下游客户.{0,24}?包括|最终使用方包括|直接供应|直接供货|常态化沟通和技术合作|深度合作|联合精调|首批通过.{0,20}?适配评测)"
)

# Internal-only deployment vs external commercial product signals
_INTERNAL_USE_RE = re.compile(
    r"(?:内部部署|辅助办公|提升工作效率|办公和研发|内部服务器部署|缩短项目研制周期|本地化部署)"
)
_EXTERNAL_COMMERCIAL_RE = re.compile(
    r"(?:为.{0,12}?客户|面向.{0,12}?客户|向客户|推出|发布|产品|解决方案|一体机|智能体平台|开发者社区|商用|落地使用|模块中集成|对外提供|大模型服务|AI\s*BOX|AI\s*TV|AI\s*PC|模组)"
)

# Cross-sector EM2016 primary-industry -> default supply-chain layer
_EM_PRIMARY_UPSTREAM = ("电子设备", "基础化工", "有色金属", "煤炭", "石油石化", "钢铁", "建材", "农林牧渔")
_EM_PRIMARY_MIDSTREAM = ("机械设备", "电力设备", "国防军工", "汽车", "轻工制造", "通信")

# Hardware/chip EM2016 sub-industries (for AI/computing concepts -> always upstream hardware)
_CHIP_HARDWARE_EM_KEYWORDS = ("半导体", "集成电路", "电子器件", "光学光电子", "元件")
_COMPUTE_HARDWARE_EM_KEYWORDS = ("计算机硬件", "专用计算机设备")

# Specific segment rules for tech/AI concept disclosures (applied AFTER industry/equity/internal checks)
_REASON_SEGMENT_RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("芯片与算力硬件", "上游", ("芯片", "GPU", "CPU", "NPU", "DCU", "半导体", "光模块", "液冷", "散热", "PCB", "高速连接器", "算力卡")),
    ("服务器与一体机", "中游", ("一体机", "AI服务器", "算力服务器", "整机", "工作站", "智算机", "操作系统", "算力设备")),
    ("智算云与算力服务", "中游", ("智算中心", "算力租赁", "数据中心", "IDC", "云计算", "云平台", "公有云", "私有云", "算力服务", "算力公共服务", "自有算力")),
    ("端侧AI与智能终端", "中游", ("AI模组", "端侧", "边缘计算", "AI BOX", "AI TV", "会议平板", "会议电视", "显控", "手机", "消费电子", "AI终端", "物联网平台", "工控机", "工业平板")),
    ("金融与政务应用", "下游", ("金融", "银行", "证券", "保险", "财税", "政务", "司法", "公安", "信创", "网安", "网络安全", "信息安全", "数据安全", "安全大模型", "安全垂域")),
    ("医疗与工业应用", "下游", ("医疗", "医院", "医药", "诊断", "健康", "流程工业", "工业智能化", "智慧工厂", "汽车零部件", "智驾", "自动驾驶")),
    ("模型平台与智能体", "中游", ("智能体", "Agent", "微调", "蒸馏", "知识库", "数字员工", "AI平台", "问答", "推理平台", "PaaS", "MaaS", "RAG", "开发者社区", "大模型平台")),
    ("软件与垂直应用", "下游", ("办公", "教育", "传媒", "剧本", "营销", "电商", "客服", "ERP", "CRM", "SaaS", "To B软件", "软件", "内容创意", "天工AI")),
)

_SEGMENT_PARENT_LAYER: dict[str, str] = {
    "芯片与算力硬件": "上游",
    "核心材料与设备": "上游",
    "服务器与一体机": "中游",
    "智算云与算力服务": "中游",
    "端侧AI与智能终端": "中游",
    "模型平台与智能体": "中游",
    "股权与资本关联": "中游",
    "金融与政务应用": "下游",
    "医疗与工业应用": "下游",
    "软件与垂直应用": "下游",
    "生态与场景应用": "下游",
    "企业内部部署": "下游",
}


def is_em_board_code(code: str | None) -> bool:
    return bool(code and code.strip().lower().startswith(EM_BOARD_CODE_PREFIX))


def strip_em_board_prefix(code: str) -> str:
    raw = code.strip()
    if raw.lower().startswith(EM_BOARD_CODE_PREFIX):
        return raw[len(EM_BOARD_CODE_PREFIX) :].strip()
    return raw


def reset_board_directory_cache() -> None:
    global _BOARD_CACHE_ITEMS, _BOARD_CACHE_EXPIRES_AT
    with _BOARD_CACHE_LOCK:
        _BOARD_CACHE_ITEMS = []
        _BOARD_CACHE_EXPIRES_AT = None


def _dc_get_json(operation: str, params: dict[str, str], timeout: tuple[float, float] = (5.0, 10.0)) -> Any:
    """Query Eastmoney datacenter-web with automatic direct-connect fallback on local proxy errors."""
    try:
        return throttled_get_json(
            _EM_DATACENTER_URL,
            host_key="eastmoney_datacenter",
            operation=operation,
            params=params,
            check_datacenter=True,
            timeout=timeout,
        )
    except (requests.exceptions.ProxyError, requests.exceptions.ConnectionError):
        return throttled_get_json(
            _EM_DATACENTER_URL,
            host_key="eastmoney_datacenter_direct",
            operation=f"{operation}_direct",
            params=params,
            check_datacenter=True,
            timeout=timeout,
            bypass_proxy=True,
        )


def _em_clist_get_json(operation: str, params: dict[str, str], timeout: tuple[float, float] = (5.0, 10.0)) -> Any:
    try:
        return throttled_get_json(
            _EM_CLIST_URL,
            host_key="eastmoney_board",
            operation=operation,
            params=params,
            timeout=timeout,
        )
    except (requests.exceptions.ProxyError, requests.exceptions.ConnectionError):
        return throttled_get_json(
            _EM_CLIST_URL,
            host_key="eastmoney_board_direct",
            operation=f"{operation}_direct",
            params=params,
            timeout=timeout,
            bypass_proxy=True,
        )


def _escape_dc_literal(val: str) -> str:
    return val.replace("\\", "").replace('"', "").strip()


def _build_board_name_variants(query: str, extra_names: list[str] | None = None) -> list[str]:
    raw = query.strip()
    stem = _SUFFIX_STRIP_RE.sub("", raw).strip()
    candidates: list[str] = []
    for item in [
        raw,
        stem,
        f"{stem}概念" if stem else "",
        f"{stem}板块" if stem else "",
        *(extra_names or []),
    ]:
        cleaned = _escape_dc_literal(item)
        if cleaned and cleaned not in candidates:
            candidates.append(cleaned)
    return candidates[:8]


def _search_datacenter_boards_live(name_variants: list[str]) -> list[dict[str, Any]]:
    if not name_variants:
        return []
    quoted = ",".join(f'"{v}"' for v in name_variants)
    payload = _dc_get_json(
        "em_dc_board_lookup",
        {
            "reportName": "RPT_F10_CORETHEME_BOARDTYPE",
            "columns": "NEW_BOARD_CODE,BOARD_NAME",
            "filter": f'(BOARD_NAME in ({quoted}))(IS_PRECISE="1")',
            "pageNumber": "1",
            "pageSize": "50",
            "source": "WEB",
            "client": "WEB",
        },
        timeout=(5.0, 10.0),
    )
    result = payload.get("result") if isinstance(payload, dict) else None
    rows = (result.get("data") or []) if isinstance(result, dict) else []
    if not rows:
        return []

    seen: dict[str, str] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        bk = str(row.get("NEW_BOARD_CODE") or "").strip()
        bname = str(row.get("BOARD_NAME") or "").strip()
        if bk and bname and bk not in seen:
            seen[bk] = bname

    total_all = int(result.get("count") or 0) if isinstance(result, dict) else 0
    out: list[dict[str, Any]] = []
    for bk, bname in seen.items():
        if len(seen) == 1 and total_all > 0:
            cnt: int | None = total_all
        else:
            cnt = _fetch_dc_board_count(bk)
        out.append({"code": bk, "name": bname, "stock_count": cnt})
    return out


def _fetch_dc_board_count(bk_code: str) -> int | None:
    try:
        payload = _dc_get_json(
            "em_dc_board_count",
            {
                "reportName": "RPT_F10_CORETHEME_BOARDTYPE",
                "columns": "SECURITY_CODE",
                "filter": f'(NEW_BOARD_CODE="{_escape_dc_literal(bk_code)}")(IS_PRECISE="1")',
                "pageNumber": "1",
                "pageSize": "1",
                "source": "WEB",
                "client": "WEB",
            },
            timeout=(4.0, 8.0),
        )
        res = payload.get("result") if isinstance(payload, dict) else None
        cnt = res.get("count") if isinstance(res, dict) else None
        return int(cnt) if cnt is not None else None
    except Exception as exc:  # noqa: BLE001
        logger.debug("Datacenter board count probe failed for %s: %s", bk_code, exc)
        return None


def _fetch_em_board_directory_live() -> list[dict[str, str]]:
    boards: list[dict[str, str]] = []
    seen: set[str] = set()
    for fs_expr, kind in (("m:90+t:3+f:!50", "CONCEPT"), ("m:90+t:2+f:!50", "INDUSTRY")):
        for pn in range(1, 10):
            payload = _em_clist_get_json(
                "em_board_directory",
                {
                    "pn": str(pn),
                    "pz": "100",
                    "po": "1",
                    "np": "1",
                    "fltt": "2",
                    "invt": "2",
                    "fid": "f3",
                    "fs": fs_expr,
                    "fields": "f12,f14",
                },
                timeout=(5.0, 10.0),
            )
            data = payload.get("data") if isinstance(payload, dict) else None
            diff = (data.get("diff") or []) if isinstance(data, dict) else []
            total = int(data.get("total") or 0) if isinstance(data, dict) else 0
            for row in diff:
                if not isinstance(row, dict):
                    continue
                code = str(row.get("f12") or "").strip()
                name = str(row.get("f14") or "").strip()
                if code and name and code not in seen:
                    seen.add(code)
                    boards.append({"code": code, "name": name, "kind": kind})
            if not diff or pn * 100 >= total:
                break
    return boards


def get_em_board_directory(
    *,
    force_refresh: bool = False,
    directory_fetcher: Callable[[], list[dict[str, str]]] | None = None,
) -> list[dict[str, str]]:
    global _BOARD_CACHE_ITEMS, _BOARD_CACHE_EXPIRES_AT
    if directory_fetcher is not None:
        return directory_fetcher()

    now = datetime.now(timezone.utc)
    with _BOARD_CACHE_LOCK:
        if not force_refresh and _BOARD_CACHE_ITEMS and _BOARD_CACHE_EXPIRES_AT and _BOARD_CACHE_EXPIRES_AT > now:
            return list(_BOARD_CACHE_ITEMS)

    fresh = _fetch_em_board_directory_live()
    if fresh:
        with _BOARD_CACHE_LOCK:
            _BOARD_CACHE_ITEMS = fresh
            _BOARD_CACHE_EXPIRES_AT = now + _BOARD_CACHE_TTL
    return fresh


def search_em_board_candidates(
    query: str,
    *,
    normalize_fn: Callable[[str], str],
    broad_filter_fn: Callable[[str], bool],
    min_stocks: int = 3,
    extra_board_names: list[str] | None = None,
    dc_searcher: Callable[[list[str]], list[dict[str, Any]]] | None = None,
    directory_fetcher: Callable[[], list[dict[str, str]]] | None = None,
    count_fetcher: Callable[[str], int | None] | None = None,
) -> list[dict[str, Any]]:
    """Search standard A-share concept/industry boards matching query."""
    norm_q = normalize_fn(query)
    if not norm_q or len(norm_q) < 2:
        return []

    if directory_fetcher is None:
        variants = _build_board_name_variants(query, extra_names=extra_board_names)
        dc_fn = dc_searcher or _search_datacenter_boards_live
        dc_hits = dc_fn(variants)
        if dc_hits:
            out: list[dict[str, Any]] = []
            for h in dc_hits[:4]:
                bname = str(h.get("name") or "").strip()
                bk = str(h.get("code") or "").strip()
                cnt = h.get("stock_count")
                if not bk or not bname:
                    continue
                if cnt is not None and int(cnt) < min_stocks:
                    continue
                if normalize_fn(bname) != norm_q and broad_filter_fn(bname):
                    continue
                out.append(
                    {
                        "code": f"{EM_BOARD_CODE_PREFIX}{bk}",
                        "name": bname,
                        "stock_count": int(cnt) if cnt is not None else None,
                    }
                )
            if out:
                return out

    try:
        boards = get_em_board_directory(directory_fetcher=directory_fetcher)
    except Exception as exc:  # noqa: BLE001
        logger.debug("Secondary push2 board directory skipped: %s", exc)
        return []

    if not boards:
        return []

    scored: list[tuple[int, dict[str, str]]] = []
    for b in boards:
        b_name = b["name"]
        b_norm = normalize_fn(b_name)
        if not b_norm:
            continue
        is_exact = b_norm == norm_q
        if not is_exact and broad_filter_fn(b_name):
            continue
        if is_exact:
            scored.append((0, b))
        elif norm_q in b_norm:
            scored.append((1, b))
        elif len(b_norm) >= 2 and b_norm in norm_q:
            scored.append((2, b))

    scored.sort(key=lambda item: (item[0], 0 if item[1]["kind"] == "CONCEPT" else 1, len(item[1]["name"])))
    probe_count = count_fetcher or _fetch_dc_board_count

    results: list[dict[str, Any]] = []
    for _score, b in scored[:4]:
        cnt = probe_count(b["code"])
        if cnt is not None and cnt < min_stocks:
            continue
        results.append(
            {
                "code": f"{EM_BOARD_CODE_PREFIX}{b['code']}",
                "name": b["name"],
                "stock_count": cnt,
            }
        )
    return results


def parse_disclosure_metadata(reason: str, *, today: date | None = None) -> tuple[str, str | None, str]:
    """Extract authentic (source_type, published_date, credibility) from a disclosure excerpt.

    - Never fabricates today's date when no date appears in the text.
    - When multiple dates appear (e.g. '2023年三季报...2025年2月2日官微'), selects the latest
      valid date <= today.
    """
    text = (reason or "").strip()
    if not text:
        return "JYS_CHAIN", None, "HIGH"

    ref_today = today or datetime.now(timezone(timedelta(hours=8))).date()
    head = text[:45]

    if any(kw in head for kw in ("招股说明书", "招股意向书", "年报", "半年报", "中报", "季报", "公告")):
        source_type = "ANNOUNCEMENT"
        credibility = "CONFIRMED"
    elif any(kw in head for kw in ("回复称", "投资者关系", "互动")):
        source_type = "HUDONGYI"
        credibility = "CONFIRMED"
    elif "研报" in head:
        source_type = "REPORT"
        credibility = "HIGH"
    else:
        source_type = "JYS_CHAIN"
        credibility = "HIGH"

    found_dates: list[date] = []
    for m in _EXPLICIT_DATE_RE.finditer(text):
        try:
            d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            if d <= ref_today:
                found_dates.append(d)
        except ValueError:
            continue

    for m in _PERIODIC_REPORT_RE.finditer(text):
        yr = int(m.group(1))
        kind = m.group(2)
        if kind == "一季报":
            d = date(yr, 4, 30)
        elif kind in {"半年报", "中报"}:
            d = date(yr, 8, 31)
        elif kind == "三季报":
            d = date(yr, 10, 31)
        else:  # 年报 published spring of yr + 1
            d = min(date(yr + 1, 4, 30), ref_today)
        if d <= ref_today:
            found_dates.append(d)

    pub_date = max(found_dates).isoformat() if found_dates else None
    return source_type, pub_date, credibility


def _fetch_batch_org_industries(codes: list[str]) -> dict[str, str]:
    """Batch-fetch EM2016 industry hierarchy ('电子设备-半导体-集成电路') via datacenter-web."""
    if not codes:
        return {}
    out: dict[str, str] = {}
    for start in range(0, len(codes), 80):
        chunk = codes[start : start + 80]
        quoted = ",".join(f'"{_escape_dc_literal(c)}"' for c in chunk)
        try:
            payload = _dc_get_json(
                "em_dc_orginfo_batch",
                {
                    "reportName": "RPT_F10_BASIC_ORGINFO",
                    "columns": "SECURITY_CODE,EM2016",
                    "filter": f"(SECURITY_CODE in ({quoted}))",
                    "pageNumber": "1",
                    "pageSize": "100",
                    "source": "WEB",
                    "client": "WEB",
                },
                timeout=(5.0, 10.0),
            )
            rows = ((payload.get("result") or {}).get("data") or []) if isinstance(payload, dict) else []
            for r in rows:
                if isinstance(r, dict):
                    code = str(r.get("SECURITY_CODE") or "").strip()
                    em2016 = str(r.get("EM2016") or "").strip()
                    if code and em2016:
                        out[code] = em2016
        except Exception as exc:  # noqa: BLE001
            logger.debug("Batch org industry lookup skipped for chunk: %s", exc)
    return out


def _short_industry_label(em2016: str | None) -> str | None:
    if not em2016:
        return None
    parts = [p.strip() for p in em2016.split("-") if p.strip()]
    if len(parts) >= 2:
        return f"{parts[1]}·{parts[2]}" if len(parts) >= 3 and parts[2] != parts[1] else parts[1]
    return parts[0] if parts else None


def _em2016_fallback_segment_and_layer(em2016: str | None) -> tuple[str, str]:
    """Cross-sector industry fallback for non-AI concepts (e.g. 固态电池, 商业航天)."""
    if not em2016:
        return "生态与场景应用", "下游"
    parts = [p.strip() for p in em2016.split("-") if p.strip()]
    primary = parts[0] if parts else ""
    secondary = _ROMAN_SUFFIX_RE.sub("", parts[1] if len(parts) >= 2 else primary).strip()
    seg = secondary or "生态与场景应用"
    if primary in _EM_PRIMARY_UPSTREAM:
        return seg, "上游"
    if primary in _EM_PRIMARY_MIDSTREAM:
        return seg, "中游"
    return seg, "下游"


def classify_board_constituent(
    reason: str,
    em2016: str | None,
    *,
    board_name: str = "",
) -> dict[str, Any]:
    """Deterministically classify a board constituent into segment, parent layer, relation semantics & relevance.

    Returns dict with keys:
      sub_segment, parent_layer, relation_tier, relation_type, relevance_weight, force_elastic
    """
    text = (reason or "").strip()
    ind = (em2016 or "").strip()
    is_chip_maker = any(kw in ind for kw in _CHIP_HARDWARE_EM_KEYWORDS)
    is_compute_hw = any(kw in ind for kw in _COMPUTE_HARDWARE_EM_KEYWORDS)
    is_direct_supply = bool(_DIRECT_SUPPLY_RE.search(text))
    has_equity_signal = bool(_EQUITY_INVEST_RE.search(text))
    has_indirect_supply = bool(_INDIRECT_SUPPLY_RE.search(text))
    has_internal_signal = bool(_INTERNAL_USE_RE.search(text))
    has_external_product = bool(_EXTERNAL_COMMERCIAL_RE.search(text))

    # 1. Pure internal office deployment (must NOT also mention external products/customers!)
    if has_internal_signal and not has_external_product and not is_direct_supply and not has_equity_signal:
        return {
            "sub_segment": "企业内部部署",
            "parent_layer": "下游",
            "relation_tier": "INDIRECT",
            "relation_type": "ECOSYSTEM",
            "relevance_weight": 20,
            "force_elastic": True,
        }

    # 2. Equity / LP investment vs indirect relay supply via investee
    if has_equity_signal:
        if has_indirect_supply or is_chip_maker or is_compute_hw:
            # e.g. 华工科技 (invests in 超擎数智 supplying optics to 幻方), 中科曙光 (27.96% stake in 海光)
            rel_tier = "INDIRECT" if has_indirect_supply else "EQUITY"
            rel_type = "INDIRECT_SUPPLY" if has_indirect_supply else "EQUITY"
            return {
                "sub_segment": "芯片与算力硬件",
                "parent_layer": "上游",
                "relation_tier": rel_tier,
                "relation_type": rel_type,
                "relevance_weight": 78,
                "force_elastic": False,
            }
        # Pure financial/LP equity investor (e.g. 九安医疗 indirectly investing in 杭州深度求索)
        return {
            "sub_segment": "股权与资本关联",
            "parent_layer": "中游",
            "relation_tier": "EQUITY",
            "relation_type": "EQUITY",
            "relevance_weight": 62,
            "force_elastic": False,
        }

    # 3. Semiconductor / IC / Compute hardware direct customer (e.g. 海光信息, 燧原科技, 沐曦股份, 大普微)
    if is_chip_maker or (is_compute_hw and is_direct_supply):
        return {
            "sub_segment": "芯片与算力硬件",
            "parent_layer": "上游",
            "relation_tier": "DIRECT",
            "relation_type": "DIRECT_SUPPLY",
            "relevance_weight": 96 if is_direct_supply else 90,
            "force_elastic": False,
        }

    # 4. Specific disclosure-text classification (avoid "内部服务器" triggering 服务器与一体机!)
    sanitized_for_server = text.replace("内部服务器", "内部环境")
    for seg_name, parent_layer, keywords in _REASON_SEGMENT_RULES:
        probe = sanitized_for_server if seg_name == "服务器与一体机" else text
        if any(kw.lower() in probe.lower() for kw in keywords):
            if is_direct_supply:
                rel_tier = "DIRECT"
                rel_type = "DIRECT_SUPPLY"
                weight = 92
            elif seg_name in {"芯片与算力硬件"}:
                rel_tier = "DIRECT"
                rel_type = "DIRECT_SUPPLY"
                weight = 88
            elif seg_name in {"服务器与一体机", "智算云与算力服务"}:
                rel_tier = "DIRECT"
                rel_type = "ECOSYSTEM"
                weight = 84
            elif seg_name in {"端侧AI与智能终端", "模型平台与智能体"}:
                rel_tier = "DIRECT"
                rel_type = "ECOSYSTEM"
                weight = 74
            else:
                rel_tier = "INDIRECT"
                rel_type = "ECOSYSTEM"
                weight = 66
            return {
                "sub_segment": seg_name,
                "parent_layer": parent_layer,
                "relation_tier": rel_tier,
                "relation_type": rel_type,
                "relevance_weight": weight,
                "force_elastic": False,
            }

    # 5. Cross-sector EM2016 fallback (cleanly handles non-AI boards like 固态电池, 商业航天, etc.)
    fb_seg, fb_parent = _em2016_fallback_segment_and_layer(em2016)
    return {
        "sub_segment": fb_seg,
        "parent_layer": fb_parent,
        "relation_tier": "DIRECT" if fb_parent in {"上游", "中游"} else "INDIRECT",
        "relation_type": "DIRECT_SUPPLY" if fb_parent == "上游" else "ECOSYSTEM",
        "relevance_weight": 60,
        "force_elastic": False,
    }


def _fetch_dc_constituents_live(bk_code: str, max_pages: int = 4) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    clean_bk = _escape_dc_literal(bk_code)
    for pn in range(1, max_pages + 1):
        payload = _dc_get_json(
            "em_dc_board_constituents",
            {
                "reportName": "RPT_F10_CORETHEME_BOARDTYPE",
                "columns": "SECURITY_CODE,SECURITY_NAME_ABBR,SELECTED_BOARD_REASON,BOARD_RANK,IS_PRECISE",
                "filter": f'(NEW_BOARD_CODE="{clean_bk}")(IS_PRECISE="1")',
                "pageNumber": str(pn),
                "pageSize": "100",
                "source": "WEB",
                "client": "WEB",
            },
            timeout=(5.0, 12.0),
        )
        res = payload.get("result") if isinstance(payload, dict) else None
        data = (res.get("data") or []) if isinstance(res, dict) else []
        total = int(res.get("count") or 0) if isinstance(res, dict) else 0
        for r in data:
            if isinstance(r, dict):
                rows.append(r)
        if not data or len(rows) >= total:
            break
    return rows


def fetch_em_board_as_chain_payload(
    code: str,
    board_name: str,
    *,
    top: int | None = None,
    exclude_fake: bool = True,
    constituent_fetcher: Callable[[str, int], list[dict[str, Any]]] | None = None,
    quote_fetcher: Callable[[list[str]], dict[str, MarketQuoteRecord]] | None = None,
    industry_fetcher: Callable[[list[str]], dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Fetch board constituents from datacenter-web, enrich industry + Tencent live quotes, and build 3-layer tree."""
    bk_code = strip_em_board_prefix(code)
    desired = min(top if (top is not None and top > 0) else 80, _HARD_MAX_CONSTITUENTS)

    if constituent_fetcher is not None:
        raw_rows = constituent_fetcher(bk_code, desired + 25)
    else:
        raw_rows = _fetch_dc_constituents_live(bk_code, max_pages=4)

    candidates: list[dict[str, Any]] = []
    seen_codes: set[str] = set()
    for row in raw_rows:
        stock_code = str(row.get("SECURITY_CODE") or row.get("f12") or "").strip()
        if not _A_SHARE_CODE_RE.match(stock_code) or stock_code in seen_codes:
            continue
        raw_name = normalize_stock_name(str(row.get("SECURITY_NAME_ABBR") or row.get("f14") or "").strip())
        if not raw_name:
            continue
        if exclude_fake and ("ST" in raw_name.upper() or "退" in raw_name):
            continue
        seen_codes.add(stock_code)

        reason = str(row.get("SELECTED_BOARD_REASON") or "").strip()
        amount_yuan = clean_float(row.get("f6"), allow_negative=False, allow_zero=True)
        turnover_yi = round(amount_yuan / 1e8, 2) if amount_yuan is not None else None
        mv_yuan = clean_float(row.get("f20"), allow_negative=False, allow_zero=False)
        mv_yi = round(mv_yuan / 1e8, 1) if mv_yuan is not None else None
        inline_em2016 = str(row.get("EM2016") or row.get("f100") or "").strip() or None

        candidates.append(
            {
                "code": stock_code,
                "name": raw_name,
                "reason": reason,
                "em2016": inline_em2016,
                "turnover_yi": turnover_yi,
                "mv_yi": mv_yi,
            }
        )

    # 1. Batch-enrich Tencent live quotes (also passed forward so post-create sync takes 0s!)
    prefetched_quotes: dict[str, MarketQuoteRecord] = {}
    all_codes = [c["code"] for c in candidates]
    if all_codes:
        try:
            q_fn = quote_fetcher or (lambda cs: TencentQuoteMarketProvider().fetch_quotes(cs))
            quotes = q_fn(all_codes)
            for c in candidates:
                q = quotes.get(c["code"])
                if q is not None:
                    prefetched_quotes[c["code"]] = q
                    if c["turnover_yi"] is None and getattr(q, "amount", None) is not None:
                        c["turnover_yi"] = round(float(q.amount), 2)
                    if c["mv_yi"] is None and getattr(q, "total_mv", None) is not None:
                        c["mv_yi"] = round(float(q.total_mv), 1)
        except Exception as exc:  # noqa: BLE001
            logger.debug("Tencent liquidity ranking enrichment skipped: %s", exc)

    # 2. Pre-select top pool (slightly wider than desired) then enrich EM2016 industry & classify accurately
    candidates.sort(
        key=lambda item: (
            -(item["turnover_yi"] if item["turnover_yi"] is not None else -1.0),
            -(item["mv_yi"] if item["mv_yi"] is not None else -1.0),
            -len(item["reason"]),
            item["code"],
        )
    )
    pool = candidates[: min(len(candidates), desired + 20)]

    need_ind = [c["code"] for c in pool if not c["em2016"]]
    if need_ind:
        ind_fn = industry_fetcher or _fetch_batch_org_industries
        ind_map = ind_fn(need_ind)
        for c in pool:
            if not c["em2016"] and c["code"] in ind_map:
                c["em2016"] = ind_map[c["code"]]

    for item in pool:
        cls = classify_board_constituent(item["reason"], item["em2016"], board_name=board_name)
        ev_src, ev_date, ev_cred = parse_disclosure_metadata(item["reason"])
        item.update(cls)
        item["industry_label"] = _short_industry_label(item["em2016"])
        item["evidence_source_type"] = ev_src
        item["evidence_date"] = ev_date
        item["credibility"] = ev_cred

    # Re-rank pool putting higher-relevance commercial/hardware stocks ahead of pure internal office adopters
    pool.sort(
        key=lambda item: (
            1 if item["force_elastic"] else 0,
            -(item["relevance_weight"] * 0.45 + min(item["turnover_yi"] or 0.0, 50.0) * 0.8 + min((item["mv_yi"] or 0.0) / 100.0, 30.0) * 0.6),
            item["code"],
        )
    )
    selected = pool[:desired]

    # Consolidate rare 1-stock segments only when total distinct segments exceed max cap
    seg_counts = Counter(item["sub_segment"] for item in selected)
    if len(seg_counts) > _MAX_CONSOLIDATED_SEGMENTS:
        top_segments = {
            seg
            for seg, cnt in seg_counts.most_common(_MAX_CONSOLIDATED_SEGMENTS)
            if cnt >= 2
        }
    else:
        top_segments = set(seg_counts.keys())

    tree_groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    stocks_payload: list[dict[str, Any]] = []
    selected_codes = {item["code"] for item in selected}

    for item in selected:
        final_seg = item["sub_segment"] if item["sub_segment"] in top_segments else "生态与场景应用"
        final_parent = (
            item["parent_layer"]
            if item["sub_segment"] in top_segments
            else _SEGMENT_PARENT_LAYER.get(final_seg, "下游")
        )
        logic_text = (
            item["reason"]
            if item["reason"]
            else f"归属「{board_name}」概念核心成分股（{final_seg}），建议结合定期报告持续补充细分供应壁垒。"
        )
        stock_entry = {
            "code": item["code"],
            "name": item["name"],
            "logic": logic_text,
            "exaggerated_count": 0,
            "fake_count": 0,
            "turnover_yi": item["turnover_yi"],
            "total_mv_yi": item["mv_yi"],
            "industry": item["industry_label"],
            "relation_tier": item["relation_tier"],
            "relation_type": item["relation_type"],
            "credibility": item["credibility"],
            "evidence_source_type": item["evidence_source_type"],
            "evidence_date": item["evidence_date"],
            "relevance_weight": item["relevance_weight"],
            "force_elastic": item["force_elastic"],
        }
        tree_groups.setdefault((final_parent, final_seg), []).append(stock_entry)
        stocks_payload.append(
            {
                **stock_entry,
                "nodes": [final_seg],
                "logics": [{"logic": logic_text}],
            }
        )

    layer_order = {"上游": 0, "中游": 1, "下游": 2}
    tree_nodes = [
        {
            "name": seg_name,
            "parent_name": parent_layer,
            "stocks": seg_stocks,
        }
        for (parent_layer, seg_name), seg_stocks in sorted(
            tree_groups.items(),
            key=lambda kv: (layer_order.get(kv[0][0], 9), -len(kv[1]), kv[0][1]),
        )
    ]

    return {
        "chains": [
            {
                "code": code,
                "name": board_name,
                "tree": tree_nodes,
                "stocks": stocks_payload,
            }
        ],
        "_prefetched_quotes": {k: v for k, v in prefetched_quotes.items() if k in selected_codes},
    }
