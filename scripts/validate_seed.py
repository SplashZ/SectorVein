#!/usr/bin/env python3
"""Automated quality gate for supply-chain seed JSON files.

Validates:
1. Top-level theme/layers/entities/relations schema completeness
2. Exactly one CORE_ANCHOR matching theme.core_entity_key
3. Strict A_SHARE field completeness (6-digit stock_code, products, market_share,
   moat_tags, tech_barrier_md, revenue_exposure, evidences)
4. Forbidden placeholder blacklist (anti-stub / anti-laziness guardrail)
5. Relation integrity (no dangling keys, self-loops, or duplicate edges)
6. Graph topology (every node weakly connected to CORE_ANCHOR, no isolated islands,
   every UNLISTED relay connects at least 2 entities)
"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import sys
from typing import Any

VALID_ENTITY_TYPES = {"CORE_ANCHOR", "A_SHARE", "UNLISTED"}
VALID_RELATION_TIERS = {"CORE", "DIRECT", "INDIRECT", "EQUITY"}
VALID_STATUS_TIERS = {"CORE_LEADER", "KEY_PLAYER", "ELASTIC"}
VALID_CREDIBILITY = {"CONFIRMED", "HIGH", "UNVERIFIED"}
VALID_RELATION_TYPES = {"DIRECT_SUPPLY", "INDIRECT_SUPPLY", "EQUITY", "ECOSYSTEM"}
VALID_STRENGTHS = {"CORE", "NORMAL"}
VALID_SOURCE_TYPES = {
    "OFFICIAL_PARTNER",
    "ANNOUNCEMENT",
    "HUDONGYI",
    "REPORT",
    "JYS_CHAIN",
    "INTERVIEW",
}

STOCK_CODE_RE = re.compile(r"^\d{6}$")

# Anti-stub patterns: catch lazy placeholders while allowing honest qualitative
# notes such as "核心主供（待草根调研补充精确份额）".
FORBIDDEN_REGEXES = [
    re.compile(r"(?i)\b(todo|tbd|fixme|lorem\s+ipsum|placeholder)\b"),
    re.compile(r"^(暂无|暂无数据|待补充|待定|待完善|示例|示例数据|测试数据|无|N/A|NA|-+)$", re.IGNORECASE),
    re.compile(r"(示例产品|示例壁垒|示例公司|待补充数据|敬请期待)"),
]


@dataclass
class ValidationResult:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    stats: dict[str, int] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0


def _is_non_empty_str(value: Any) -> bool:
    return isinstance(value, str) and len(value.strip()) > 0


def _check_placeholder(text: str, field_path: str, errors: list[str]) -> None:
    stripped = text.strip()
    for pattern in FORBIDDEN_REGEXES:
        if pattern.search(stripped):
            errors.append(f"[PLACEHOLDER] {field_path} 包含禁用占位文本: {stripped!r}")
            return


def _scan_placeholders(obj: Any, path: str, errors: list[str]) -> None:
    if isinstance(obj, str):
        _check_placeholder(obj, path, errors)
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            _scan_placeholders(item, f"{path}[{idx}]", errors)
    elif isinstance(obj, dict):
        for key, value in obj.items():
            _scan_placeholders(value, f"{path}.{key}", errors)


def validate_seed_data(data: Any) -> ValidationResult:
    result = ValidationResult()
    errors = result.errors
    warnings = result.warnings

    if not isinstance(data, dict):
        errors.append("[SCHEMA] 根节点必须是 JSON 对象")
        return result

    # 1. Global placeholder scan
    _scan_placeholders(data, "root", errors)

    # 2. Theme metadata
    theme = data.get("theme")
    if not isinstance(theme, dict):
        errors.append("[SCHEMA] 缺少 theme 对象")
        return result

    for req_key in ("slug", "name", "description", "core_entity_key"):
        if not _is_non_empty_str(theme.get(req_key)):
            errors.append(f"[SCHEMA] theme.{req_key} 必须为非空字符串")

    core_entity_key = str(theme.get("core_entity_key") or "").strip()

    # 3. Layers
    layers = data.get("layers")
    layer_codes: set[str] = set()
    if not isinstance(layers, list) or len(layers) == 0:
        errors.append("[SCHEMA] layers 必须为非空数组")
    else:
        for idx, layer in enumerate(layers):
            if not isinstance(layer, dict):
                errors.append(f"[SCHEMA] layers[{idx}] 必须为对象")
                continue
            code = layer.get("code")
            if not _is_non_empty_str(code):
                errors.append(f"[SCHEMA] layers[{idx}].code 不能为空")
            elif code in layer_codes:
                errors.append(f"[SCHEMA] layers[{idx}].code 重复: {code}")
            else:
                layer_codes.add(code)
            if not _is_non_empty_str(layer.get("name")):
                errors.append(f"[SCHEMA] layers[{idx}].name 不能为空")
            if not isinstance(layer.get("sort_order"), int):
                errors.append(f"[SCHEMA] layers[{idx}].sort_order 必须为整数")

    # 4. Entities
    entities = data.get("entities")
    if not isinstance(entities, list) or len(entities) == 0:
        errors.append("[SCHEMA] entities 必须为非空数组")
        return result

    entity_map: dict[str, dict[str, Any]] = {}
    stock_codes_seen: set[str] = set()
    anchor_keys: list[str] = []
    a_share_count = 0
    unlisted_count = 0

    for idx, ent in enumerate(entities):
        prefix = f"entities[{idx}]"
        if not isinstance(ent, dict):
            errors.append(f"[SCHEMA] {prefix} 必须为对象")
            continue

        key = ent.get("key")
        if not _is_non_empty_str(key):
            errors.append(f"[SCHEMA] {prefix}.key 不能为空")
            continue
        if key in entity_map:
            errors.append(f"[SCHEMA] {prefix}.key 重复: {key}")
            continue
        entity_map[key] = ent
        label = f"{prefix}({key})"

        entity_type = ent.get("entity_type")
        if entity_type not in VALID_ENTITY_TYPES:
            errors.append(f"[SCHEMA] {label}.entity_type 非法: {entity_type!r}")

        if not _is_non_empty_str(ent.get("name")):
            errors.append(f"[SCHEMA] {label}.name 不能为空")

        layer_code = ent.get("layer_code")
        if layer_code not in layer_codes:
            errors.append(f"[SCHEMA] {label}.layer_code 未在 layers 中定义: {layer_code!r}")

        if not _is_non_empty_str(ent.get("sub_segment")):
            errors.append(f"[SCHEMA] {label}.sub_segment 不能为空")

        relation_tier = ent.get("relation_tier")
        if relation_tier not in VALID_RELATION_TIERS:
            errors.append(f"[SCHEMA] {label}.relation_tier 非法: {relation_tier!r}")

        credibility = ent.get("credibility")
        if credibility not in VALID_CREDIBILITY:
            errors.append(f"[SCHEMA] {label}.credibility 非法: {credibility!r}")

        if entity_type == "CORE_ANCHOR":
            anchor_keys.append(key)
            if relation_tier != "CORE":
                errors.append(f"[SCHEMA] 核心锚点 {label}.relation_tier 必须为 CORE")
        elif entity_type == "UNLISTED":
            unlisted_count += 1
            if ent.get("stock_code"):
                warnings.append(f"[DATA] 非上市中继节点 {label} 不应包含 A 股代码")
        elif entity_type == "A_SHARE":
            a_share_count += 1
            if relation_tier == "CORE":
                errors.append(f"[SCHEMA] A 股节点 {label}.relation_tier 不应为 CORE")

            status_tier = ent.get("status_tier")
            if status_tier not in VALID_STATUS_TIERS:
                errors.append(f"[SCHEMA] A 股节点 {label}.status_tier 必须为 {sorted(VALID_STATUS_TIERS)}: {status_tier!r}")

            stock_code = ent.get("stock_code")
            if not isinstance(stock_code, str) or not STOCK_CODE_RE.match(stock_code):
                errors.append(f"[DATA] A 股节点 {label}.stock_code 必须为 6 位数字: {stock_code!r}")
            elif stock_code in stock_codes_seen:
                errors.append(f"[DATA] A 股节点 {label}.stock_code 重复: {stock_code}")
            else:
                stock_codes_seen.add(stock_code)

            # Required research fields for A_SHARE
            if not _is_non_empty_str(ent.get("industry")):
                errors.append(f"[DATA] {label}.industry (所属行业) 不能为空")

            if not _is_non_empty_str(ent.get("revenue_exposure")):
                errors.append(f"[DATA] {label}.revenue_exposure (昇腾业务敞口/占比说明) 不能为空")

            moat_tags = ent.get("moat_tags")
            if not isinstance(moat_tags, list) or len(moat_tags) == 0 or not all(_is_non_empty_str(t) for t in moat_tags):
                errors.append(f"[DATA] {label}.moat_tags 必须为非空字符串数组")

            tech_barrier = ent.get("tech_barrier_md")
            if not _is_non_empty_str(tech_barrier) or len(tech_barrier.strip()) < 15:
                errors.append(f"[DATA] {label}.tech_barrier_md 不能为空且至少 15 字，禁止敷衍简写")

            products = ent.get("products")
            if not isinstance(products, list) or len(products) == 0:
                errors.append(f"[DATA] {label}.products 必须至少包含 1 项供应产品")
            else:
                for p_idx, prod in enumerate(products):
                    p_label = f"{label}.products[{p_idx}]"
                    if not isinstance(prod, dict):
                        errors.append(f"[DATA] {p_label} 必须为对象")
                        continue
                    for p_key in ("product_name", "target_customer", "market_share", "description"):
                        if not _is_non_empty_str(prod.get(p_key)):
                            errors.append(f"[DATA] {p_label}.{p_key} 不能为空")

            evidences = ent.get("evidences")
            if not isinstance(evidences, list) or len(evidences) == 0:
                errors.append(f"[EVIDENCE] {label}.evidences 必须至少包含 1 条可溯源证据")
            else:
                for e_idx, ev in enumerate(evidences):
                    e_label = f"{label}.evidences[{e_idx}]"
                    if not isinstance(ev, dict):
                        errors.append(f"[EVIDENCE] {e_label} 必须为对象")
                        continue
                    if ev.get("source_type") not in VALID_SOURCE_TYPES:
                        errors.append(f"[EVIDENCE] {e_label}.source_type 非法: {ev.get('source_type')!r}")
                    if not _is_non_empty_str(ev.get("title")):
                        errors.append(f"[EVIDENCE] {e_label}.title 不能为空")
                    if not _is_non_empty_str(ev.get("excerpt")):
                        errors.append(f"[EVIDENCE] {e_label}.excerpt 不能为空")

    if len(anchor_keys) != 1:
        errors.append(f"[TOPOLOGY] 必须且仅能存在 1 个 CORE_ANCHOR，当前发现 {len(anchor_keys)} 个: {anchor_keys}")
    elif anchor_keys[0] != core_entity_key:
        errors.append(
            f"[TOPOLOGY] theme.core_entity_key ({core_entity_key!r}) 与 CORE_ANCHOR ({anchor_keys[0]!r}) 不一致"
        )

    # 5. Relations & Graph Topology
    relations = data.get("relations")
    if not isinstance(relations, list) or len(relations) == 0:
        errors.append("[TOPOLOGY] relations 必须为非空数组")
        return result

    undirected_adj: dict[str, set[str]] = defaultdict(set)
    degree_count: dict[str, int] = defaultdict(int)
    seen_edges: set[tuple[str, str, str]] = set()

    for idx, rel in enumerate(relations):
        r_label = f"relations[{idx}]"
        if not isinstance(rel, dict):
            errors.append(f"[TOPOLOGY] {r_label} 必须为对象")
            continue

        src = rel.get("source_key")
        tgt = rel.get("target_key")
        rtype = rel.get("relation_type")
        strength = rel.get("strength", "NORMAL")

        if src not in entity_map:
            errors.append(f"[TOPOLOGY] {r_label}.source_key 指向不存在的节点: {src!r}")
        if tgt not in entity_map:
            errors.append(f"[TOPOLOGY] {r_label}.target_key 指向不存在的节点: {tgt!r}")
        if src == tgt and src is not None:
            errors.append(f"[TOPOLOGY] {r_label} 不允许自环边: {src!r}")
        if rtype not in VALID_RELATION_TYPES:
            errors.append(f"[TOPOLOGY] {r_label}.relation_type 非法: {rtype!r}")
        if strength not in VALID_STRENGTHS:
            errors.append(f"[TOPOLOGY] {r_label}.strength 非法: {strength!r}")
        if not _is_non_empty_str(rel.get("edge_label")):
            errors.append(f"[TOPOLOGY] {r_label}.edge_label 不能为空")

        if src in entity_map and tgt in entity_map and src != tgt and rtype in VALID_RELATION_TYPES:
            edge_sig = (src, tgt, rtype)
            if edge_sig in seen_edges:
                errors.append(f"[TOPOLOGY] {r_label} 重复边: {edge_sig}")
            else:
                seen_edges.add(edge_sig)
                undirected_adj[src].add(tgt)
                undirected_adj[tgt].add(src)
                degree_count[src] += 1
                degree_count[tgt] += 1

    # Weak connectivity from CORE_ANCHOR
    if core_entity_key in entity_map:
        visited: set[str] = {core_entity_key}
        queue: deque[str] = deque([core_entity_key])
        while queue:
            curr = queue.popleft()
            for nxt in undirected_adj.get(curr, ()):
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)

        for key, ent in entity_map.items():
            if key == core_entity_key:
                continue
            if key not in visited:
                errors.append(
                    f"[TOPOLOGY] 节点 {key}({ent.get('name')}) 无法连通到核心锚点 {core_entity_key}（存在孤立节点/孤岛）"
                )
            elif ent.get("entity_type") == "UNLISTED" and degree_count[key] < 2:
                errors.append(
                    f"[TOPOLOGY] 非上市中继节点 {key}({ent.get('name')}) 仅连接了 {degree_count[key]} 条边，未起到中继传导作用"
                )

    result.stats = {
        "layers": len(layer_codes),
        "entities_total": len(entity_map),
        "a_share_count": a_share_count,
        "unlisted_count": unlisted_count,
        "relations_count": len(seen_edges),
    }
    return result


def validate_seed_file(path: Path) -> ValidationResult:
    result = ValidationResult()
    if not path.exists():
        result.errors.append(f"[IO] 种子文件不存在: {path}")
        return result
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        result.errors.append(f"[IO] JSON 解析失败: {exc}")
        return result
    return validate_seed_data(data)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate investment supply-chain seed JSON.")
    parser.add_argument("seed_path", type=Path, help="Path to seed JSON file (e.g. backend/data/seed_ascend.json)")
    args = parser.parse_args(argv)

    res = validate_seed_file(args.seed_path)

    if res.stats:
        print(
            f"[STATS] layers={res.stats['layers']}, entities={res.stats['entities_total']} "
            f"(A_SHARE={res.stats['a_share_count']}, UNLISTED={res.stats['unlisted_count']}), "
            f"relations={res.stats['relations_count']}"
        )

    for w in res.warnings:
        print(f"WARN  {w}")

    if res.ok:
        print(f"[PASS] {args.seed_path} 校验通过（0 错误，{len(res.warnings)} 警告）")
        return 0

    for err in res.errors:
        print(f"FAIL  {err}", file=sys.stderr)
    print(f"[FAIL] {args.seed_path} 校验未通过：共 {len(res.errors)} 项错误", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
