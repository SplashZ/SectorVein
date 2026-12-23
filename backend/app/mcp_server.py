"""SectorVein Strict Read-Only MCP stdio Server (M10).

Design invariants:
- Strictly READ-ONLY: exposes ONLY 6 whitelisted read tools; ZERO write/delete/sync tools.
- Pure stdio JSON-RPC hygiene: ALL logs & startup notices go strictly to `sys.stderr`;
  ZERO `print()` calls exist in this file (enforced by scripts/check_static_gates.py).
- Zero-dependency graceful degradation: if optional `mcp` SDK is not installed, writes
  a clean install instruction to `sys.stderr` and exits with status 2 without traceback.
- Error redaction: all errors returned as structured `isError=True` payloads with local
  paths and secrets scrubbed via `redact_sensitive_text`.

Run with:
    python -m app.mcp_server
"""

from __future__ import annotations

import asyncio
from collections import defaultdict, deque
import importlib.util
import json
import logging
import sys
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from .database import SessionLocal, init_db
from .models import Entity, SectorCatalog, Theme, ThemeRelation
from .routers.themes import get_theme_entity_detail, get_theme_graph, list_themes
from .services.comps_service import build_theme_comps
from .services.http_client import sanitize_diagnostic_text


def _configure_stderr_logging() -> logging.Logger:
    log = logging.getLogger("sectorvein.mcp")
    if not log.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("[%(asctime)s] %(levelname)s %(name)s: %(message)s"))
        log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False
    return log


logger = _configure_stderr_logging()

# Strict Read-Only Tool Registry (NEVER add write/delete/mutate tools here)
READONLY_TOOL_SCHEMAS: tuple[dict[str, Any], ...] = (
    {
        "name": "list_themes",
        "description": "Read-only: list all available supply-chain themes in SectorVein with stock counts and core leaders.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "get_theme_graph",
        "description": "Read-only: return full supply-chain topology (layers, nodes with latest quotes/purity, and directed edges) for a theme slug.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "Theme slug, e.g. 'huawei-ascend'"},
            },
            "required": ["slug"],
            "additionalProperties": False,
        },
    },
    {
        "name": "trace_entity_paths",
        "description": "Read-only: trace bidirectional supply-chain penetration paths between a target entity and the theme core anchor.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "Theme slug"},
                "entity_id": {"type": "integer", "description": "Entity ID inside the theme"},
            },
            "required": ["slug", "entity_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_entity_detail",
        "description": "Read-only: return full research dossier (products, barriers, freshness-tagged evidences, market quotes & 4Q/3Y financials) for an entity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "Theme slug"},
                "entity_id": {"type": "integer", "description": "Entity ID"},
            },
            "required": ["slug", "entity_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "compare_segment_peers",
        "description": "Read-only: run institutional 28-digit Decimal A-share Comps comparison (Median/P25/P75, negative-denominator exclusions, low-sample warnings).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "Theme slug"},
                "sub_segment": {"type": "string", "description": "Optional sub-segment filter"},
                "layer_code": {"type": "string", "description": "Optional layer filter: upstream | midstream | downstream"},
            },
            "required": ["slug"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_sector_catalog",
        "description": "Read-only: search local SQLite fused sector & concept catalog (zero external network calls).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Optional Chinese keyword or code substring"},
                "limit": {"type": "integer", "description": "Max rows (1-50, default 20)"},
            },
            "additionalProperties": False,
        },
    },
)

READONLY_TOOL_NAMES: frozenset[str] = frozenset(t["name"] for t in READONLY_TOOL_SCHEMAS)


def _trace_entity_paths_readonly(db: Session, slug: str, entity_id: int) -> dict[str, Any]:
    theme = db.scalar(select(Theme).where(Theme.slug == slug))
    if theme is None:
        raise ValueError(f"Theme '{slug}' not found")

    relations = db.scalars(select(ThemeRelation).where(ThemeRelation.theme_id == theme.id)).all()
    adj_undirected: dict[int, list[tuple[int, ThemeRelation]]] = defaultdict(list)
    upstream: list[dict[str, Any]] = []
    downstream: list[dict[str, Any]] = []
    ent_ids: set[int] = {entity_id}
    if theme.core_entity_id is not None:
        ent_ids.add(theme.core_entity_id)

    for rel in relations:
        adj_undirected[rel.source_entity_id].append((rel.target_entity_id, rel))
        adj_undirected[rel.target_entity_id].append((rel.source_entity_id, rel))
        ent_ids.add(rel.source_entity_id)
        ent_ids.add(rel.target_entity_id)

    ent_map = {
        e.id: e
        for e in db.scalars(select(Entity).where(Entity.id.in_(ent_ids))).all()
    }
    if entity_id not in ent_map:
        raise ValueError(f"Entity {entity_id} not found")

    for rel in relations:
        if rel.target_entity_id == entity_id and rel.source_entity_id in ent_map:
            src = ent_map[rel.source_entity_id]
            upstream.append(
                {
                    "entity_id": src.id,
                    "name": src.name,
                    "stock_code": src.stock_code,
                    "relation_type": rel.relation_type,
                    "edge_label": rel.edge_label,
                }
            )
        elif rel.source_entity_id == entity_id and rel.target_entity_id in ent_map:
            dst = ent_map[rel.target_entity_id]
            downstream.append(
                {
                    "entity_id": dst.id,
                    "name": dst.name,
                    "stock_code": dst.stock_code,
                    "relation_type": rel.relation_type,
                    "edge_label": rel.edge_label,
                }
            )

    # Shortest paths (up to 4 hops) from entity_id to core_entity_id
    core_paths: list[list[dict[str, Any]]] = []
    core_id = theme.core_entity_id
    if core_id is not None and core_id != entity_id:
        queue: deque[list[int]] = deque([[entity_id]])
        max_depth = 4
        while queue and len(core_paths) < 5:
            path = queue.popleft()
            if len(path) - 1 >= max_depth:
                continue
            cur = path[-1]
            for nxt, _rel in adj_undirected.get(cur, []):
                if nxt in path:
                    continue
                new_path = [*path, nxt]
                if nxt == core_id:
                    core_paths.append(
                        [
                            {
                                "entity_id": nid,
                                "name": ent_map[nid].name if nid in ent_map else f"#{nid}",
                                "stock_code": ent_map[nid].stock_code if nid in ent_map else None,
                            }
                            for nid in new_path
                        ]
                    )
                else:
                    queue.append(new_path)

    target = ent_map[entity_id]
    return {
        "theme_slug": theme.slug,
        "entity_id": target.id,
        "name": target.name,
        "stock_code": target.stock_code,
        "upstream": upstream,
        "downstream": downstream,
        "core_paths": core_paths,
    }


def _search_sector_catalog_readonly(db: Session, query: str = "", limit: int = 20) -> dict[str, Any]:
    capped = max(1, min(int(limit or 20), 50))
    q = (query or "").strip().lower()
    stmt = (
        select(SectorCatalog)
        .where(SectorCatalog.status == "AVAILABLE")
        .order_by(SectorCatalog.is_hot.desc(), SectorCatalog.hot_rank.asc(), SectorCatalog.id.asc())
    )
    rows = db.scalars(stmt).all()
    if q:
        rows = [
            r
            for r in rows
            if q in r.name.lower()
            or q in r.normalized_name.lower()
            or (r.external_code and q in r.external_code.lower())
        ]
    items = [
        {
            "id": r.id,
            "name": r.name,
            "category": r.category,
            "is_hot": r.is_hot,
            "stock_count": r.stock_count,
            "external_code": r.external_code,
        }
        for r in rows[:capped]
    ]
    return {"query": query, "total_matched": len(rows), "items": items}


def dispatch_readonly_tool(
    tool_name: str,
    arguments: dict[str, Any] | None = None,
    *,
    session_factory: sessionmaker[Session] | None = None,
) -> dict[str, Any]:
    """Execute one whitelisted read-only MCP tool; returns MCP CallToolResult-shaped dict."""
    args = arguments or {}
    if tool_name not in READONLY_TOOL_NAMES:
        return {
            "isError": True,
            "content": [
                {
                    "type": "text",
                    "text": f"Rejected: tool '{sanitize_diagnostic_text(tool_name)}' is not in the read-only whitelist.",
                }
            ],
        }

    factory = session_factory or SessionLocal
    try:
        with factory() as db:
            if tool_name == "list_themes":
                data: Any = [t.model_dump(mode="json") for t in list_themes(db)]
            elif tool_name == "get_theme_graph":
                slug = str(args.get("slug") or "").strip()
                if not slug:
                    raise ValueError("Missing required parameter 'slug'")
                data = get_theme_graph(slug, db).model_dump(mode="json")
            elif tool_name == "trace_entity_paths":
                slug = str(args.get("slug") or "").strip()
                entity_id = int(args["entity_id"])
                data = _trace_entity_paths_readonly(db, slug, entity_id)
            elif tool_name == "get_entity_detail":
                slug = str(args.get("slug") or "").strip()
                entity_id = int(args["entity_id"])
                data = get_theme_entity_detail(slug, entity_id, db).model_dump(mode="json")
            elif tool_name == "compare_segment_peers":
                slug = str(args.get("slug") or "").strip()
                if not slug:
                    raise ValueError("Missing required parameter 'slug'")
                theme = db.scalar(select(Theme).where(Theme.slug == slug))
                if theme is None:
                    raise ValueError(f"Theme '{slug}' not found")
                sub_segment = args.get("sub_segment")
                layer_code = args.get("layer_code")
                data = build_theme_comps(
                    db,
                    theme,
                    sub_segment=str(sub_segment) if sub_segment else None,
                    layer_code=str(layer_code) if layer_code else None,
                ).model_dump(mode="json")
            elif tool_name == "search_sector_catalog":
                data = _search_sector_catalog_readonly(
                    db,
                    query=str(args.get("query") or ""),
                    limit=int(args.get("limit") or 20),
                )
            else:
                raise ValueError(f"Unsupported tool: {tool_name}")

        return {
            "isError": False,
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(data, ensure_ascii=False, indent=2),
                }
            ],
        }
    except Exception as exc:  # noqa: BLE001
        safe_msg = sanitize_diagnostic_text(f"{type(exc).__name__}: {exc}")
        logger.warning("Read-only MCP tool '%s' error: %s", tool_name, safe_msg)
        return {
            "isError": True,
            "content": [{"type": "text", "text": safe_msg}],
        }


async def _run_mcp_stdio_server() -> int:
    if not importlib.util.find_spec("mcp"):
        sys.stderr.write(
            "SectorVein MCP Server requires optional dependency 'mcp'.\n"
            "Install it inside your virtualenv with: pip install mcp\n"
        )
        sys.stderr.flush()
        return 2

    from mcp.server import Server  # type: ignore[import-not-found]
    from mcp.server.stdio import stdio_server  # type: ignore[import-not-found]
    from mcp.types import TextContent, Tool  # type: ignore[import-not-found]

    init_db()
    server = Server("sectorvein-readonly")

    @server.list_tools()
    async def _list_tools():
        return [
            Tool(
                name=t["name"],
                description=t["description"],
                inputSchema=t["inputSchema"],
            )
            for t in READONLY_TOOL_SCHEMAS
        ]

    @server.call_tool()
    async def _call_tool(name: str, arguments: dict[str, Any] | None):
        res = dispatch_readonly_tool(name, arguments or {})
        text_items = [TextContent(type="text", text=c["text"]) for c in res["content"]]
        if res["isError"]:
            raise RuntimeError(text_items[0].text if text_items else "MCP tool error")
        return text_items

    logger.info("Starting SectorVein read-only MCP stdio server (%d tools)...", len(READONLY_TOOL_SCHEMAS))
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())
    return 0


def main() -> int:
    return asyncio.run(_run_mcp_stdio_server())


if __name__ == "__main__":
    raise SystemExit(main())
