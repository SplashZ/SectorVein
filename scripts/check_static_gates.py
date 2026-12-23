#!/usr/bin/env python3
"""Static AST quality & safety gates for SectorVein backend and scripts.

Enforced rules:
  [DT]   No deprecated `datetime.utcnow()` or naive `datetime.now()` (without tz arg) in backend/app/.
  [ENV]  No direct `os.getenv(...)` / `os.environ.get(...)` / `os.environ[...]` reads outside backend/app/config.py.
  [YAML] No unsafe `yaml.load(...)` calls (must use `yaml.safe_load`).
  [MCP]  No bare `print(...)` calls inside backend/app/mcp_server.py (protects stdio JSON-RPC).
"""

from __future__ import annotations

import ast
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_APP_DIR = REPO_ROOT / "backend" / "app"
SCRIPTS_DIR = REPO_ROOT / "scripts"
CONFIG_FILE = (BACKEND_APP_DIR / "config.py").resolve()
MCP_FILE = (BACKEND_APP_DIR / "mcp_server.py").resolve()


def _iter_python_files(root: Path) -> list[Path]:
    if not root.exists():
        return []
    out: list[Path] = []
    for path in sorted(root.rglob("*.py")):
        parts = set(path.parts)
        if parts & {".venv", "venv", "__pycache__", "node_modules", ".pytest_cache"}:
            continue
        out.append(path)
    return out


def _call_dotted_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _call_dotted_name(node.value)
        return f"{parent}.{node.attr}" if parent else node.attr
    return ""


def check_file(path: Path) -> list[str]:
    violations: list[str] = []
    resolved = path.resolve()
    rel = resolved.relative_to(REPO_ROOT).as_posix()
    in_backend_app = BACKEND_APP_DIR.resolve() in resolved.parents

    try:
        source = resolved.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=rel)
    except SyntaxError as exc:
        return [f"[SYNTAX] {rel}:{exc.lineno}: {exc.msg}"]

    for node in ast.walk(tree):
        # Rule [YAML]: disallow yaml.load(...) everywhere
        if isinstance(node, ast.Call):
            dotted = _call_dotted_name(node.func)
            if dotted == "yaml.load":
                violations.append(f"[YAML] {rel}:{node.lineno}: use yaml.safe_load() instead of yaml.load()")

            # Rule [DT]: enforce timezone-aware datetime calls inside backend/app
            if in_backend_app:
                if dotted in {"datetime.utcnow", "datetime.datetime.utcnow"}:
                    violations.append(
                        f"[DT] {rel}:{node.lineno}: deprecated datetime.utcnow(); use datetime.now(timezone.utc)"
                    )
                elif dotted in {"datetime.now", "datetime.datetime.now"}:
                    has_tz = bool(node.args) or any(kw.arg == "tz" for kw in node.keywords)
                    if not has_tz:
                        violations.append(
                            f"[DT] {rel}:{node.lineno}: bare datetime.now() without timezone; pass timezone.utc or explicit tz"
                        )

            # Rule [ENV]: centralize env reads in backend/app/config.py
            if in_backend_app and resolved != CONFIG_FILE:
                if dotted in {"os.getenv", "os.environ.get"}:
                    violations.append(
                        f"[ENV] {rel}:{node.lineno}: direct {dotted}() outside backend/app/config.py"
                    )

            # Rule [MCP]: forbid bare print() in mcp_server.py
            if resolved == MCP_FILE and dotted == "print":
                violations.append(
                    f"[MCP] {rel}:{node.lineno}: bare print() forbidden in mcp_server.py (writes pollute stdio JSON-RPC)"
                )

        # Rule [ENV]: os.environ["KEY"] subscript reads outside config.py
        if in_backend_app and resolved != CONFIG_FILE and isinstance(node, ast.Subscript):
            if _call_dotted_name(node.value) == "os.environ":
                violations.append(
                    f"[ENV] {rel}:{node.lineno}: direct os.environ[...] access outside backend/app/config.py"
                )

    return violations


def run_all_gates() -> list[str]:
    targets = _iter_python_files(BACKEND_APP_DIR) + _iter_python_files(SCRIPTS_DIR)
    all_violations: list[str] = []
    for path in targets:
        all_violations.extend(check_file(path))
    return all_violations


def main() -> int:
    violations = run_all_gates()
    if violations:
        print(f"STATIC GATES FAILED ({len(violations)} violation(s)):")
        for item in violations:
            print(f"  - {item}")
        return 1
    print("STATIC GATES PASS: 0 violations (DT / ENV / YAML / MCP)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
