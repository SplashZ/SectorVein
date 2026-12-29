#!/usr/bin/env python3
"""Read-only offline/local environment diagnostic tool for SectorVein (`scripts/doctor.py`)."""

from __future__ import annotations

import argparse
from importlib import import_module
import json
import os
from pathlib import Path
import sqlite3
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import bypass_proxy_for_cn_data, jys_chain_repo_path
from app.database import DEFAULT_DB_PATH, init_db


REQUIRED_PACKAGES = ("fastapi", "sqlalchemy", "pydantic", "requests", "pandas", "akshare", "baostock")
REQUIRED_TABLES = (
    "themes",
    "theme_layers",
    "entities",
    "theme_entities",
    "supplied_products",
    "theme_relations",
    "research_evidences",
    "market_snapshots",
    "financial_reports",
    "sync_logs",
    "sector_catalog",
    "sector_search_cache",
    "catalog_meta",
    "async_tasks",
    "entity_intel_cache",
)
REQUIRED_MARKET_COLS = {
    "turnover_rate",
    "amount",
    "circ_mv",
    "main_net_inflow",
    "provider_timestamp",
    "is_stale",
    "fallback_from",
}
REQUIRED_THEME_COLS = {
    "topology_fingerprint",
    "topology_updated_at",
    "last_topology_check_at",
}
REQUIRED_THEME_ENTITY_COLS = {
    "manual_fields_json",
    "origin_source",
    "last_seen_in_source_at",
    "health_status",
    "health_reasons_json",
}


def run_doctor(*, offline: bool = True) -> dict:
    checks: list[dict[str, str]] = []

    # 1. Python version
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    py_ok = sys.version_info >= (3, 11)
    checks.append(
        {
            "name": "python_version",
            "status": "OK" if py_ok else "ERROR",
            "detail": f"Python {py_ver}" + ("" if py_ok else " (requires >= 3.11)"),
        }
    )

    # 2. Core packages
    missing_pkgs: list[str] = []
    for pkg in REQUIRED_PACKAGES:
        try:
            import_module(pkg)
        except Exception:
            missing_pkgs.append(pkg)
    checks.append(
        {
            "name": "backend_dependencies",
            "status": "OK" if not missing_pkgs else "ERROR",
            "detail": "核心依赖齐全" if not missing_pkgs else f"缺失依赖: {', '.join(missing_pkgs)}",
        }
    )

    # 3. Database & schema check
    db_path = Path(DEFAULT_DB_PATH)
    if db_path.exists():
        try:
            init_db()
            with sqlite3.connect(str(db_path)) as conn:
                integrity = conn.execute("PRAGMA integrity_check").fetchone()
                tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
                ms_cols = {row[1] for row in conn.execute("PRAGMA table_info(market_snapshots)").fetchall()}
                th_cols = {row[1] for row in conn.execute("PRAGMA table_info(themes)").fetchall()}
                te_cols = {row[1] for row in conn.execute("PRAGMA table_info(theme_entities)").fetchall()}
            missing_tables = sorted(set(REQUIRED_TABLES) - tables)
            missing_cols = sorted(
                (REQUIRED_MARKET_COLS - ms_cols)
                | (REQUIRED_THEME_COLS - th_cols)
                | (REQUIRED_THEME_ENTITY_COLS - te_cols)
            )
            if integrity and integrity[0] == "ok" and not missing_tables and not missing_cols:
                checks.append(
                    {
                        "name": "sqlite_schema_integrity",
                        "status": "OK",
                        "detail": f"SQLite 完整性 OK（{len(tables)} 张表，M6–M11 扩展列齐全）",
                    }
                )
            else:
                checks.append(
                    {
                        "name": "sqlite_schema_integrity",
                        "status": "ERROR",
                        "detail": f"完整性={integrity} 缺表={missing_tables} 缺列={missing_cols}",
                    }
                )
        except Exception as exc:  # noqa: BLE001
            checks.append(
                {
                    "name": "sqlite_schema_integrity",
                    "status": "ERROR",
                    "detail": f"SQLite 检查失败: {type(exc).__name__}",
                }
            )
    else:
        parent_writable = db_path.parent.exists() and os.access(db_path.parent, os.W_OK)
        checks.append(
            {
                "name": "sqlite_schema_integrity",
                "status": "WARN" if parent_writable else "ERROR",
                "detail": "数据库尚未首次创建（数据目录可写，启动后端将自动建库）"
                if parent_writable
                else "数据库目录不存在或不可写",
            }
        )

    # 4. Seed file check
    seed_path = BACKEND_DIR / "data" / "seed_ascend.json"
    if seed_path.exists():
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        from validate_seed import validate_seed_data

        data = json.loads(seed_path.read_text(encoding="utf-8"))
        res = validate_seed_data(data)
        checks.append(
            {
                "name": "seed_ascend_gate",
                "status": "OK" if res.ok else "ERROR",
                "detail": f"seed_ascend.json 校验通过（{res.stats.get('entities_total', 0)} 节点）"
                if res.ok
                else f"seed_ascend.json 校验失败（{len(res.errors)} 项错误）",
            }
        )
    else:
        checks.append({"name": "seed_ascend_gate", "status": "ERROR", "detail": "缺少 seed_ascend.json"})

    # 5. jys-chain isolated .venv check (redacted path)
    jys_repo = jys_chain_repo_path()
    jys_ready = (jys_repo / ".venv" / "Scripts" / "python.exe").exists() or (
        jys_repo / ".venv" / "bin" / "python"
    ).exists()
    checks.append(
        {
            "name": "industry_chain_adapter",
            "status": "OK" if jys_ready else "WARN",
            "detail": "产业链采集独立虚拟环境就绪" if jys_ready else "未检测到产业链采集独立环境（离线使用不受影响）",
        }
    )

    # 6. Proxy mode
    checks.append(
        {
            "name": "cn_network_proxy_mode",
            "status": "OK",
            "detail": "BYPASS_PROXY_FOR_CN_DATA=true（直连国内源）"
            if bypass_proxy_for_cn_data()
            else "BYPASS_PROXY_FOR_CN_DATA=false（跟随系统代理）",
        }
    )

    overall = "OK"
    if any(c["status"] == "ERROR" for c in checks):
        overall = "ERROR"
    elif any(c["status"] == "WARN" for c in checks):
        overall = "WARN"

    return {
        "mode": "offline" if offline else "full",
        "overall_status": overall,
        "checks": checks,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="SectorVein environment diagnostic check")
    parser.add_argument("--offline", action="store_true", default=True, help="Run read-only offline checks only")
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    args = parser.parse_args()

    report = run_doctor(offline=args.offline)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"SectorVein Doctor [{report['overall_status']}]")
        for c in report["checks"]:
            print(f"  [{c['status']:5s}] {c['name']}: {c['detail']}")
    return 0 if report["overall_status"] != "ERROR" else 1


if __name__ == "__main__":
    raise SystemExit(main())
