"""Loose-coupled adapter for local d:\\Workspace\\jys-chain industry chain discovery data.

Supports:
- Mode A (zero browser dependency): parse jys-chain exported JSON (QueryResult / ChainDetail) or raw .cache JSON
- Mode B (optional live pull): import jys_crawler.JysClient when keyword is provided
- Enforces docs/SPEC.md Section 4.1 rules:
  * exclude_fake=True filters community fake_count > 0 entries
  * 6-digit A-share regex classifies A_SHARE vs non-A-share (UNLISTED or skipped)
  * exaggerated_count > 0 downgrades initial credibility to UNVERIFIED
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
import sys
from typing import Any

DEFAULT_JYS_REPO = Path(r"d:\Workspace\jys-chain")
A_SHARE_CODE_RE = re.compile(r"^(00|30|60|68|43|83|87|88|92)\d{4}$")

MIDSTREAM_KEYWORDS = ("整机", "服务器", "OEM", "ODM", "代工", "板卡", "一体机", "伙伴", "超节点", "参股", "代理")
DOWNSTREAM_KEYWORDS = ("应用", "大模型", "软件", "算力", "租赁", "运维", "云", "IDC", "智算中心", "CANN", "生态", "算法")


@dataclass(slots=True)
class ParsedJysCandidate:
    entity_type: str  # A_SHARE | UNLISTED
    stock_code: str | None
    name: str
    layer_code: str  # upstream | midstream | downstream
    sub_segment: str
    credibility: str  # HIGH | UNVERIFIED
    jys_logic: str
    exaggerated_count: int
    fake_count: int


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


def infer_layer_code(segment_name: str, logic_text: str = "") -> str:
    combined = f"{segment_name} {logic_text}"
    if any(kw in segment_name for kw in DOWNSTREAM_KEYWORDS):
        return "downstream"
    if any(kw in segment_name for kw in MIDSTREAM_KEYWORDS):
        return "midstream"
    if any(kw in combined for kw in DOWNSTREAM_KEYWORDS):
        return "downstream"
    if any(kw in combined for kw in MIDSTREAM_KEYWORDS):
        return "midstream"
    return "upstream"


def _iter_raw_records(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalize both jys-chain QueryResult/ChainDetail JSON and raw .cache/query_*.json payloads."""
    items: list[dict[str, Any]] = []

    # Format 1: Standardized QueryResult -> chains[].tree[].stocks[] or chains[].stocks[]
    chains = payload.get("chains")
    if isinstance(chains, list):
        for chain in chains:
            if not isinstance(chain, dict):
                continue
            tree = chain.get("tree")
            if isinstance(tree, list) and tree:
                for node in tree:
                    seg_name = str(node.get("name") or chain.get("name") or "未分类赛道").strip()
                    for st in node.get("stocks") or []:
                        if isinstance(st, dict):
                            items.append(
                                {
                                    "code": st.get("code") or st.get("symbol"),
                                    "name": st.get("name"),
                                    "sub_segment": seg_name,
                                    "logic": st.get("logic") or "",
                                    "exaggerated_count": int(st.get("exaggerated_count") or 0),
                                    "fake_count": int(st.get("fake_count") or 0),
                                }
                            )
            elif isinstance(chain.get("stocks"), list):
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
                            "logic": logic_text,
                            "exaggerated_count": int(st.get("exaggerated_count") or 0),
                            "fake_count": int(st.get("fake_count") or 0),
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
                            "logic": st.get("content") or st.get("logic") or "",
                            "exaggerated_count": int(st.get("exaggerated_count") or 0),
                            "fake_count": int(st.get("fake_count") or 0),
                        }
                    )
            for child in node_obj.get("child_list") or node_obj.get("children") or []:
                if isinstance(child, dict):
                    _walk_ai(child, seg)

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
) -> JysParseSummary:
    raw_items = _iter_raw_records(payload)
    filtered_fake = 0
    skipped_non_a = 0
    downgraded_unverified = 0

    seen_keys: set[str] = set()
    candidates: list[ParsedJysCandidate] = []

    for row in raw_items:
        name = str(row.get("name") or "").strip()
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
        logic = str(row.get("logic") or "").strip()
        layer_code = infer_layer_code(sub_segment, logic)

        if exaggerated_count > 0:
            credibility = "UNVERIFIED"
            downgraded_unverified += 1
        else:
            credibility = "HIGH"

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
            )
        )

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


def fetch_jys_by_keyword(keyword: str, jys_repo: Path = DEFAULT_JYS_REPO) -> dict[str, Any]:
    """Mode B: invoke local jys_crawler.JysClient when user triggers live keyword pull."""
    src_dir = jys_repo / "src"
    if src_dir.exists() and str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))
    try:
        from jys_crawler import JysClient  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            f"jys_crawler package unavailable (checked {src_dir}); pass json_path or raw_payload for Mode A offline import."
        ) from exc

    with JysClient() as client:
        res = client.query(keyword)
        return res.model_dump(mode="json")
