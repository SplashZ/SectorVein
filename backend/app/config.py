"""Runtime configuration and domestic finance proxy controls."""

from __future__ import annotations

from contextlib import contextmanager
import os
from pathlib import Path
from typing import Iterator

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")

PROXY_ENV_KEYS = (
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "http_proxy",
    "https_proxy",
    "all_proxy",
)


def _as_bool(raw: str | None, default: bool = False) -> bool:
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _as_float(raw: str | None, default: float) -> float:
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def bypass_proxy_for_cn_data() -> bool:
    """Whether to bypass Windows/system HTTP proxy for domestic CN finance APIs."""
    return _as_bool(os.getenv("BYPASS_PROXY_FOR_CN_DATA"), default=False)


def financial_sync_delay_seconds() -> float:
    """Polite delay between per-stock financial API requests to avoid rate limits."""
    return max(0.0, _as_float(os.getenv("FINANCIAL_SYNC_DELAY_SECONDS"), default=1.0))


def enable_scheduler() -> bool:
    """Whether to enable APScheduler post-close auto-sync on app startup."""
    if os.getenv("PYTEST_CURRENT_TEST"):
        return False
    return _as_bool(os.getenv("ENABLE_SCHEDULER"), default=False)


@contextmanager
def cn_data_network_context(force_bypass: bool | None = None) -> Iterator[None]:
    """Optionally clear proxy env vars while fetching domestic CN financial endpoints."""
    should_bypass = bypass_proxy_for_cn_data() if force_bypass is None else force_bypass
    if not should_bypass:
        yield
        return

    saved: dict[str, str | None] = {k: os.environ.get(k) for k in PROXY_ENV_KEYS}
    saved_no_proxy = os.environ.get("NO_PROXY")
    try:
        for k in PROXY_ENV_KEYS:
            os.environ.pop(k, None)
        os.environ["NO_PROXY"] = "*"
        yield
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if saved_no_proxy is None:
            os.environ.pop("NO_PROXY", None)
        else:
            os.environ["NO_PROXY"] = saved_no_proxy
