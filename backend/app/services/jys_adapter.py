"""Loose-coupled adapter for local d:\\Workspace\\jys-chain industry chain discovery data.

Supports:
- Mode A (zero browser dependency): parse jys-chain exported JSON (QueryResult / ChainDetail) or raw .cache JSON
- Mode B (isolated subprocess live pull): invoke jys-chain's own .venv CLI (`python -m jys_crawler ...`) with
  strict timeout & clean JSON stdout parsing so Playwright never collides with FastAPI's venv or asyncio loop
- Cross-industry upstream / midstream / downstream layer inference (respecting native tree hints + universal
  cross-sector keywords + balanced fallback)
- Enforces docs/SPEC.md Section 4.1 rules:
  * exclude_fake=True filters community fake_count > 0 entries
  * 6-digit A-share regex classifies A_SHARE vs non-A-share (UNLISTED or skipped)
  * exaggerated_count > 0 downgrades initial credibility to UNVERIFIED
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import logging
import os
from pathlib import Path
import re
import subprocess
from typing import Any

from ..config import jys_chain_repo_path
from .data_providers import normalize_stock_name

logger = logging.getLogger(__name__)

DEFAULT_JYS_REPO = jys_chain_repo_path()
A_SHARE_CODE_RE = re.compile(r"^(00|30|60|68|43|83|87|88|92)\d{4}$")

# Universal cross-industry layer keywords (ordered by specificity)
UPSTREAM_KEYWORDS = (
    "上游",
    "原材料",
    "原料",
    "材料",
    "矿",
    "资源",
    "前驱体",
    "正极",
    "负极",
    "电解质",
    "隔膜",
    "芯片",
    "半导体",
    "元器件",
    "零部件",
    "核心部件",
    "传感器",
    "减速器",
    "电机",
    "丝杠",
    "轴承",
    "光模块",
    "光通信",
    "连接器",
    "PCB",
    "CCL",
    "载板",
    "液冷",
    "散热",
    "电源",
    "设备",
    "装备",
    "仪器",
    "光刻",
    "刻蚀",
    "封测",
    "晶圆",
    "密码芯片",
    "安全芯片",
    "基础硬件",
    "基础软件",
    "操作系统",
    "数据库",
    "中间件",
    "基材",
    "耗材",
    "试剂",
    "API",
    "原料药",
)

MIDSTREAM_KEYWORDS = (
    "中游",
    "整机",
    "服务器",
    "OEM",
    "ODM",
    "代工",
    "板卡",
    "一体机",
    "伙伴",
    "超节点",
    "参股",
    "代理",
    "制造",
    "组装",
    "模组",
    "总成",
    "本体",
    "电芯",
    "电池",
    "PACK",
    "防火墙",
    "态势感知",
    "终端安全",
    "数据安全",
    "云安全",
    "工控安全",
    "安全产品",
    "安全网关",
    "密码产品",
    "身份认证",
    "零信任",
    "入侵检测",
    "蜜罐",
    "安全软件",
    "网络安全",
    "信息安全",
    "系统集成",
    "平台",
    "核心产品",
    "主机",
    "终端",
    "整车",
    "卫星制造",
    "火箭",
    "器械制造",
    "制药",
)

DOWNSTREAM_KEYWORDS = (
    "下游",
    "应用",
    "大模型",
    "算法",
    "算力",
    "租赁",
    "运维",
    "运营",
    "云服务",
    "云计算",
    "IDC",
    "智算中心",
    "数据中心",
    "CANN",
    "生态",
    "服务",
    "安全服务",
    "安全运营",
    "托管",
    "测评",
    "密评",
    "等保",
    "政企",
    "政务",
    "金融",
    "银行",
    "运营商",
    "电信",
    "工业互联网",
    "车联网",
    "物联网",
    "消费",
    "零售",
    "医疗服务",
    "医院",
    "解决方案",
    "场景",
    "商业化",
    "渠道",
    "分销",
    "交付",
    "客户",
)


@dataclass(slots=True)
class ParsedJysCandidate:
    entity_type: str  # A_SHARE | UNLISTED
    stock_code: str | None
    name: str
    layer_code: str  # upstream | midstream | downstream
    sub_segment: str
    credibility: str  # CONFIRMED | HIGH | UNVERIFIED
    jys_logic: str
    exaggerated_count: int
    fake_count: int
    turnover_yi: float | None = None
    total_mv_yi: float | None = None
    industry: str | None = None
    relation_tier: str | None = None  # DIRECT | INDIRECT | EQUITY
    relation_type: str | None = None  # DIRECT_SUPPLY | INDIRECT_SUPPLY | EQUITY | ECOSYSTEM
    evidence_source_type: str | None = None  # ANNOUNCEMENT | HUDONGYI | REPORT | JYS_CHAIN
    evidence_date: str | None = None  # YYYY-MM-DD or None
    relevance_weight: int = 50
    force_elastic: bool = False


@dataclass(slots=True)
class JysParseSummary:
    candidates: list[ParsedJysCandidate]
    filtered_fake_count: int
    skipped_non_a_share_count: int
    downgraded_unverified_count: int


def extract_6digit_code(raw_code: str | None) -> str | None:
    if not raw_code:
        return None
    cleaned = re.sub(r"^(sh|sz|bj|hk|us)", "", raw_code.strip(), flags=re.IGNORECASE)
    cleaned = cleaned.split(".")[0].strip()
    if A_SHARE_CODE_RE.match(cleaned):
        return cleaned
    return None


def infer_layer_code(segment_name: str, logic_text: str = "", parent_hint: str = "") -> str:
    """Cross-industry layer classifier prioritizing native tree hints, then segment & logic keywords."""
    seg = (segment_name or "").strip()
    parent = (parent_hint or "").strip()
    header = f"{parent} {seg}".strip()

    # 1. Explicit upstream / midstream / downstream markers from industry tree
    if "下游" in header:
        return "downstream"
    if "中游" in header:
        return "midstream"
    if "上游" in header:
        return "upstream"

    # 2. Segment-name keyword match (highest precision)
    if any(kw in seg for kw in DOWNSTREAM_KEYWORDS):
        return "downstream"
    if any(kw in seg for kw in MIDSTREAM_KEYWORDS):
        return "midstream"
    if any(kw in seg for kw in UPSTREAM_KEYWORDS):
        return "upstream"

    # 3. Parent-name + logic text fallback
    combined = f"{parent} {logic_text}".strip()
    if any(kw in combined for kw in DOWNSTREAM_KEYWORDS):
        return "downstream"
    if any(kw in combined for kw in MIDSTREAM_KEYWORDS):
        return "midstream"
    return "upstream"


def balance_layer_distribution(candidates: list[ParsedJysCandidate]) -> None:
    """Prevent lopsided graphs where 100% of flat segments fell into a single layer."""
    if len(candidates) < 6:
        return
    present_layers = {c.layer_code for c in candidates}
    if len(present_layers) >= 2:
        return

    # Group by sub_segment preserving encounter order
    seg_order: list[str] = []
    seg_groups: dict[str, list[ParsedJysCandidate]] = {}
    for c in candidates:
        if c.sub_segment not in seg_groups:
            seg_order.append(c.sub_segment)
            seg_groups[c.sub_segment] = []
        seg_groups[c.sub_segment].append(c)

    if len(seg_order) < 2:
        return

    # Distribute segments cleanly across upstream -> midstream -> downstream
    total_segs = len(seg_order)
    for idx, seg in enumerate(seg_order):
        if total_segs == 2:
            target_layer = "upstream" if idx == 0 else "midstream"
        else:
            ratio = idx / total_segs
            if ratio < 0.4:
                target_layer = "upstream"
            elif ratio < 0.75:
                target_layer = "midstream"
            else:
                target_layer = "downstream"
        for item in seg_groups[seg]:
            item.layer_code = target_layer


def _parse_optional_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _iter_raw_records(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalize both jys-chain QueryResult/ChainDetail JSON and raw .cache/query_*.json payloads."""
    items: list[dict[str, Any]] = []

    # Format 1: Standardized QueryResult -> chains[].tree[] + chains[].stocks[]
    chains = payload.get("chains")
    if isinstance(chains, list):
        for chain in chains:
            if not isinstance(chain, dict):
                continue
            stock_lookup: dict[str, dict[str, Any]] = {}
            for st in chain.get("stocks") or []:
                if isinstance(st, dict):
                    sym = extract_6digit_code(str(st.get("code") or st.get("symbol") or ""))
                    if sym:
                        stock_lookup[sym] = st

            tree = chain.get("tree")
            if isinstance(tree, list) and tree:
                for node in tree:
                    if not isinstance(node, dict):
                        continue
                    seg_name = str(node.get("name") or chain.get("name") or "未分类赛道").strip()
                    parent_hint = str(node.get("parent_name") or node.get("path") or "").strip()
                    node_stocks = node.get("stocks")
                    if isinstance(node_stocks, list) and node_stocks:
                        for st in node_stocks:
                            if not isinstance(st, dict):
                                continue
                            raw_code = st.get("code") or st.get("symbol")
                            sym = extract_6digit_code(str(raw_code or ""))
                            extra = stock_lookup.get(sym, {}) if sym else {}
                            items.append(
                                {
                                    "code": raw_code,
                                    "name": st.get("name") or extra.get("name"),
                                    "sub_segment": seg_name,
                                    "parent_hint": parent_hint,
                                    "logic": st.get("logic") or "",
                                    "exaggerated_count": int(st.get("exaggerated_count") or extra.get("exaggerated_count") or 0),
                                    "fake_count": int(st.get("fake_count") or extra.get("fake_count") or 0),
                                    "turnover_yi": _parse_optional_float(st.get("turnover_yi") or extra.get("turnover_yi")),
                                    "total_mv_yi": _parse_optional_float(st.get("total_mv_yi") or extra.get("total_mv_yi")),
                                    "industry": st.get("industry") or extra.get("industry"),
                                    "relation_tier": st.get("relation_tier") or extra.get("relation_tier"),
                                    "relation_type": st.get("relation_type") or extra.get("relation_type"),
                                    "credibility": st.get("credibility") or extra.get("credibility"),
                                    "evidence_source_type": st.get("evidence_source_type") or extra.get("evidence_source_type"),
                                    "evidence_date": st.get("evidence_date") or extra.get("evidence_date"),
                                    "relevance_weight": st.get("relevance_weight") or extra.get("relevance_weight"),
                                    "force_elastic": bool(st.get("force_elastic") or extra.get("force_elastic")),
                                }
                            )
                    elif isinstance(node.get("stock_codes"), list) and node["stock_codes"]:
                        # Normalized dual-view: tree stores stock_codes referencing chain.stocks[]
                        for raw_code in node["stock_codes"]:
                            sym = extract_6digit_code(str(raw_code or ""))
                            extra = stock_lookup.get(sym, {}) if sym else {}
                            if not extra:
                                continue
                            logics = extra.get("logics") or []
                            logic_text = ""
                            if isinstance(logics, list):
                                for lg in logics:
                                    if isinstance(lg, dict) and str(lg.get("node") or "").strip() == seg_name:
                                        logic_text = str(lg.get("logic") or "")
                                        break
                                if not logic_text and logics:
                                    first = logics[0]
                                    logic_text = str(first.get("logic", "")) if isinstance(first, dict) else str(first)
                            items.append(
                                {
                                    "code": extra.get("code") or extra.get("symbol") or raw_code,
                                    "name": extra.get("name"),
                                    "sub_segment": seg_name,
                                    "parent_hint": parent_hint,
                                    "logic": logic_text,
                                    "exaggerated_count": int(extra.get("exaggerated_count") or 0),
                                    "fake_count": int(extra.get("fake_count") or 0),
                                    "turnover_yi": _parse_optional_float(extra.get("turnover_yi")),
                                }
                            )
            if not items and isinstance(chain.get("stocks"), list):
                for st in chain["stocks"]:
                    if not isinstance(st, dict):
                        continue
                    nodes = st.get("nodes") or []
                    seg_name = str(nodes[0] if nodes else chain.get("name") or "未分类赛道").strip()
                    logics = st.get("logics") or []
                    logic_text = ""
                    if isinstance(logics, list) and logics:
                        first_logic = logics[0]
                        logic_text = str(first_logic.get("logic", "")) if isinstance(first_logic, dict) else str(first_logic)
                    items.append(
                        {
                            "code": st.get("code") or st.get("symbol"),
                            "name": st.get("name"),
                            "sub_segment": seg_name,
                            "parent_hint": "",
                            "logic": logic_text,
                            "exaggerated_count": int(st.get("exaggerated_count") or 0),
                            "fake_count": int(st.get("fake_count") or 0),
                            "turnover_yi": _parse_optional_float(st.get("turnover_yi")),
                        }
                    )
        if items:
            return items

    # Format 2: Raw .cache/query_*.json (ai_list.data[]) or query_code_*.json (stock_tree.data)
    inner = payload.get("payload") if isinstance(payload.get("payload"), dict) else payload
    raw_roots: list[dict[str, Any]] = []
    if isinstance(inner, dict):
        ai_data = (inner.get("ai_list") or {}).get("data")
        if isinstance(ai_data, list):
            raw_roots.extend(x for x in ai_data if isinstance(x, dict))
        st_data = (inner.get("stock_tree") or {}).get("data")
        if isinstance(st_data, dict):
            raw_roots.append(st_data)
        elif isinstance(st_data, list):
            raw_roots.extend(x for x in st_data if isinstance(x, dict))

    if raw_roots:
        def _walk_ai(node_obj: dict[str, Any], parent_seg: str) -> None:
            seg = str(node_obj.get("name") or node_obj.get("group_name") or parent_seg or "未分类赛道").strip()
            for st in node_obj.get("stock_list") or []:
                if isinstance(st, dict):
                    items.append(
                        {
                            "code": st.get("stock_code") or st.get("code"),
                            "name": st.get("stock_name") or st.get("name"),
                            "sub_segment": seg,
                            "parent_hint": parent_seg,
                            "logic": st.get("content") or st.get("logic") or "",
                            "exaggerated_count": int(st.get("exaggerated_count") or 0),
                            "fake_count": int(st.get("fake_count") or 0),
                            "turnover_yi": _parse_optional_float(st.get("turnover_yi")),
                        }
                    )
            for child in node_obj.get("child_list") or node_obj.get("children") or []:
                if isinstance(child, dict):
                    _walk_ai(child, f"{parent_seg} {seg}".strip())

        for entry in raw_roots:
            _walk_ai(entry, "")
        if items:
            return items

    # Format 3: Direct ChainDetail object with tree / stocks
    if isinstance(payload.get("tree"), list):
        return _iter_raw_records({"chains": [payload]})
    if isinstance(payload.get("stocks"), list):
        return _iter_raw_records({"chains": [payload]})

    return items


def parse_jys_payload(
    payload: dict[str, Any],
    *,
    exclude_fake: bool = True,
    skip_non_a_share: bool = False,
    balance_layers: bool = False,
) -> JysParseSummary:
    raw_items = _iter_raw_records(payload)
    filtered_fake = 0
    skipped_non_a = 0
    downgraded_unverified = 0

    seen_keys: set[str] = set()
    candidates: list[ParsedJysCandidate] = []

    for row in raw_items:
        name = normalize_stock_name(str(row.get("name") or ""))
        if not name:
            continue

        fake_count = int(row.get("fake_count") or 0)
        exaggerated_count = int(row.get("exaggerated_count") or 0)
        if exclude_fake and fake_count > 0:
            filtered_fake += 1
            continue

        raw_code = str(row.get("code") or "").strip()
        stock_code = extract_6digit_code(raw_code)
        if stock_code is None:
            if skip_non_a_share:
                skipped_non_a += 1
                continue
            entity_type = "UNLISTED"
            dedup_key = f"UNLISTED::{name}"
        else:
            entity_type = "A_SHARE"
            dedup_key = f"A_SHARE::{stock_code}"

        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)

        sub_segment = str(row.get("sub_segment") or "待归类细分环节").strip()[:80]
        parent_hint = str(row.get("parent_hint") or "").strip()
        logic = str(row.get("logic") or "").strip()
        layer_code = infer_layer_code(sub_segment, logic, parent_hint=parent_hint)

        if exaggerated_count > 0:
            credibility = "UNVERIFIED"
            downgraded_unverified += 1
        elif row.get("credibility") in {"CONFIRMED", "HIGH", "UNVERIFIED"}:
            credibility = str(row["credibility"])
        else:
            credibility = "HIGH"

        raw_rel_weight = row.get("relevance_weight")
        rel_weight = int(raw_rel_weight) if isinstance(raw_rel_weight, (int, float)) else 50

        candidates.append(
            ParsedJysCandidate(
                entity_type=entity_type,
                stock_code=stock_code,
                name=name,
                layer_code=layer_code,
                sub_segment=sub_segment,
                credibility=credibility,
                jys_logic=logic,
                exaggerated_count=exaggerated_count,
                fake_count=fake_count,
                turnover_yi=_parse_optional_float(row.get("turnover_yi")),
                total_mv_yi=_parse_optional_float(row.get("total_mv_yi")),
                industry=str(row["industry"]).strip()[:120] if row.get("industry") else None,
                relation_tier=str(row["relation_tier"]).strip() if row.get("relation_tier") else None,
                relation_type=str(row["relation_type"]).strip() if row.get("relation_type") else None,
                evidence_source_type=str(row["evidence_source_type"]).strip() if row.get("evidence_source_type") else None,
                evidence_date=str(row["evidence_date"]).strip() if row.get("evidence_date") else None,
                relevance_weight=rel_weight,
                force_elastic=bool(row.get("force_elastic")),
            )
        )

    if balance_layers:
        balance_layer_distribution(candidates)

    return JysParseSummary(
        candidates=candidates,
        filtered_fake_count=filtered_fake,
        skipped_non_a_share_count=skipped_non_a,
        downgraded_unverified_count=downgraded_unverified,
    )


def load_jys_json_file(json_path: str | Path) -> dict[str, Any]:
    path = Path(json_path)
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"jys-chain JSON file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _resolve_jys_python(jys_repo: Path = DEFAULT_JYS_REPO) -> Path:
    candidates = [
        jys_repo / ".venv" / "Scripts" / "python.exe",
        jys_repo / ".venv" / "bin" / "python",
    ]
    for py in candidates:
        if py.exists():
            return py
    raise RuntimeError(f"产业链采集环境未就绪（未找到 {jys_repo / '.venv'}）")


def run_jys_cli(
    cli_args: list[str],
    *,
    jys_repo: Path = DEFAULT_JYS_REPO,
    timeout_seconds: int = 40,
) -> dict[str, Any]:
    """Run jys_crawler CLI in its own isolated .venv subprocess and return parsed JSON."""
    py_exe = _resolve_jys_python(jys_repo)
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    src_path = str((jys_repo / "src").resolve())
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{src_path}{os.pathsep}{existing_pp}" if existing_pp else src_path

    cmd = [str(py_exe), "-m", "jys_crawler", *cli_args]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(jys_repo),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError(f"产业链数据检索超时（超过 {timeout_seconds} 秒），请稍后重试") from exc
    except OSError as exc:
        raise RuntimeError(f"无法启动产业链数据采集子进程：{exc}") from exc

    stdout_text = (proc.stdout or "").strip()
    parsed: dict[str, Any] | None = None
    if stdout_text:
        try:
            parsed = json.loads(stdout_text)
        except json.JSONDecodeError:
            # Handle rare case where extra lines precede JSON object
            idx = stdout_text.find("{")
            if idx != -1:
                try:
                    parsed = json.loads(stdout_text[idx:])
                except json.JSONDecodeError:
                    parsed = None

    if proc.returncode == 4:
        # NotFoundError from jys_crawler
        return {"ok": False, "not_found": True, "message": (parsed or {}).get("message", "未找到匹配产业链")}
    if proc.returncode != 0:
        err_msg = (parsed or {}).get("message") or (proc.stderr or stdout_text or f"exit_code={proc.returncode}")[:240]
        raise RuntimeError(f"产业链数据检索失败：{err_msg}")
    if not isinstance(parsed, dict):
        raise RuntimeError("产业链数据返回格式异常（非有效 JSON）")
    return parsed


def fetch_jys_hot_sectors(
    *,
    forward_looking: bool = False,
    jys_repo: Path = DEFAULT_JYS_REPO,
    timeout_seconds: int = 35,
) -> list[dict[str, Any]]:
    args = ["hot"]
    if forward_looking:
        args.append("--forward")
    data = run_jys_cli(args, jys_repo=jys_repo, timeout_seconds=timeout_seconds)
    sectors = data.get("sectors")
    if not isinstance(sectors, list):
        return []
    out: list[dict[str, Any]] = []
    for s in sectors:
        if isinstance(s, dict) and s.get("code") and s.get("name"):
            out.append(
                {
                    "code": str(s["code"]).strip(),
                    "name": str(s["name"]).strip(),
                    "stock_count": int(s["stock_count"]) if s.get("stock_count") is not None else None,
                }
            )
    return out


def search_jys_candidates(
    keyword: str,
    *,
    jys_repo: Path = DEFAULT_JYS_REPO,
    timeout_seconds: int = 35,
) -> list[dict[str, Any]]:
    data = run_jys_cli(["search", keyword, "--no-manual"], jys_repo=jys_repo, timeout_seconds=timeout_seconds)
    if data.get("not_found"):
        return []
    raw_list = data.get("ai_candidates") or data.get("candidates") or []
    if not isinstance(raw_list, list):
        return []
    seen_codes: set[str] = set()
    out: list[dict[str, Any]] = []
    for item in raw_list:
        if not isinstance(item, dict):
            continue
        code = str(item.get("code") or "").strip()
        name = str(item.get("name") or "").strip()
        if not code or not name or code in seen_codes:
            continue
        seen_codes.add(code)
        raw_cnt = item.get("stock_count")
        parsed_cnt = int(raw_cnt) if raw_cnt is not None and str(raw_cnt).isdigit() else None
        stock_count = parsed_cnt if (parsed_cnt is not None and parsed_cnt > 0) else None
        out.append({"code": code, "name": name, "stock_count": stock_count})
    return out


def fetch_jys_by_code(
    code: str,
    *,
    sort_by: str = "turnover",
    top: int | None = None,
    exclude_fake: bool = True,
    jys_repo: Path = DEFAULT_JYS_REPO,
    timeout_seconds: int = 45,
) -> dict[str, Any]:
    args = ["query", code, "--by-code", "--no-manual", "--view", "normalized", "--sort-by", sort_by]
    if exclude_fake:
        args.append("--exclude-fake")
    if top is not None and top >= 1:
        args.extend(["--top", str(top)])
    data = run_jys_cli(args, jys_repo=jys_repo, timeout_seconds=timeout_seconds)
    if data.get("not_found"):
        raise ValueError(data.get("message") or f"未找到编码为 {code} 的产业链数据")
    return data


def fetch_jys_by_keyword(
    keyword: str,
    jys_repo: Path = DEFAULT_JYS_REPO,
    timeout_seconds: int = 45,
) -> dict[str, Any]:
    """Mode B: invoke local jys_crawler CLI in subprocess when user triggers live keyword pull."""
    data = run_jys_cli(
        ["query", keyword, "--no-manual", "--view", "normalized", "--sort-by", "turnover", "--exclude-fake"],
        jys_repo=jys_repo,
        timeout_seconds=timeout_seconds,
    )
    if data.get("not_found"):
        raise ValueError(data.get("message") or f"未找到与「{keyword}」匹配的产业链")
    return data
