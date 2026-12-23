"""Runtime configuration and thread-safe domestic finance proxy controls."""

from __future__ import annotations

from contextlib import contextmanager
import os
from pathlib import Path
import threading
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

# Reference-counted lock protecting process-global os.environ mutations for libraries
# (like akshare/baostock) that cannot accept an explicit requests.Session(trust_env=False).
_PROXY_CTX_LOCK = threading.Lock()
_PROXY_REFCOUNT = 0
_PROXY_SAVED: dict[str, str | None] = {}
_PROXY_SAVED_NO_PROXY: str | None = None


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


def _as_int(raw: str | None, default: int) -> int:
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def bypass_proxy_for_cn_data() -> bool:
    """Whether to bypass Windows/system HTTP proxy for domestic CN finance APIs."""
    return _as_bool(os.getenv("BYPASS_PROXY_FOR_CN_DATA"), default=False)


def financial_sync_delay_seconds() -> float:
    """Polite delay between per-stock financial API requests to avoid rate limits."""
    return max(0.0, _as_float(os.getenv("FINANCIAL_SYNC_DELAY_SECONDS"), default=1.0))


def eastmoney_min_interval_seconds() -> float:
    """Minimum spacing (seconds) between consecutive Eastmoney host requests."""
    if os.getenv("PYTEST_CURRENT_TEST"):
        return 0.0
    return max(0.0, _as_float(os.getenv("EASTMONEY_MIN_INTERVAL_SECONDS"), default=0.8))


def ths_min_interval_seconds() -> float:
    """Minimum spacing (seconds) between consecutive THS host requests."""
    if os.getenv("PYTEST_CURRENT_TEST"):
        return 0.0
    return max(0.0, _as_float(os.getenv("THS_MIN_INTERVAL_SECONDS"), default=1.0))


def provider_cb_failure_threshold() -> int:
    """Consecutive failures before a provider circuit breaker opens."""
    return max(1, _as_int(os.getenv("PROVIDER_CB_FAILURE_THRESHOLD"), default=3))


def provider_cb_cooldown_seconds() -> float:
    """Cooldown window (seconds) before an open circuit breaker enters HALF_OPEN."""
    return max(1.0, _as_float(os.getenv("PROVIDER_CB_COOLDOWN_SECONDS"), default=180.0))


def akshare_full_market_timeout_seconds() -> float:
    """Hard subprocess timeout (seconds) for full-market AkShare spot/board pulls."""
    return max(5.0, _as_float(os.getenv("AKSHARE_FULL_MARKET_TIMEOUT_SECONDS"), default=25.0))


def database_url_override() -> str | None:
    """Return explicit DATABASE_URL override when configured."""
    val = os.getenv("DATABASE_URL")
    return val.strip() if val and val.strip() else None


def jys_chain_repo_path() -> Path:
    """Return configured local jys-chain repository path."""
    return Path(os.getenv("JYS_CHAIN_REPO", r"d:\Workspace\jys-chain"))


def bocha_api_key() -> str | None:
    """Optional Bocha web search API key for news fallback (zero-key default works without it)."""
    val = os.getenv("BOCHA_API_KEY")
    return val.strip() if val and val.strip() else None


def tavily_api_key() -> str | None:
    """Optional Tavily web search API key for news fallback."""
    val = os.getenv("TAVILY_API_KEY")
    return val.strip() if val and val.strip() else None


def searxng_base_url() -> str | None:
    """Optional self-hosted SearXNG base URL for news fallback."""
    val = os.getenv("SEARXNG_BASE_URL")
    return val.strip().rstrip("/") if val and val.strip() else None


def vision_api_key() -> str | None:
    """Optional Vision LLM API key for screenshot stock extraction (M8)."""
    for key_name in ("VISION_API_KEY", "OPENAI_API_KEY"):
        val = os.getenv(key_name)
        if val and val.strip():
            return val.strip()
    return None


def vision_api_base_url() -> str:
    """OpenAI-compatible base URL for optional Vision extraction (M8)."""
    val = os.getenv("VISION_API_BASE_URL") or os.getenv("OPENAI_BASE_URL")
    return val.strip().rstrip("/") if val and val.strip() else "https://api.openai.com/v1"


def vision_model_name() -> str:
    """Model ID for optional Vision extraction (M8)."""
    val = os.getenv("VISION_MODEL")
    return val.strip() if val and val.strip() else "gpt-4o-mini"


def llm_api_key() -> str | None:
    """Optional OpenAI-compatible LLM API key for M10 research report extraction."""
    for key_name in ("LLM_API_KEY", "OPENAI_API_KEY"):
        val = os.getenv(key_name)
        if val and val.strip():
            return val.strip()
    return None


def llm_api_base_url() -> str:
    """OpenAI-compatible base URL for optional M10 LLM extraction."""
    val = os.getenv("LLM_API_BASE_URL") or os.getenv("OPENAI_BASE_URL")
    return val.strip().rstrip("/") if val and val.strip() else "https://api.openai.com/v1"


def llm_model_name() -> str:
    """Model ID for optional M10 LLM extraction."""
    val = os.getenv("LLM_MODEL")
    return val.strip() if val and val.strip() else "gpt-4o-mini"


def is_pytest_running() -> bool:
    return bool(os.getenv("PYTEST_CURRENT_TEST"))


def enable_scheduler() -> bool:
    """Whether to enable APScheduler post-close auto-sync on app startup."""
    if is_pytest_running():
        return False
    return _as_bool(os.getenv("ENABLE_SCHEDULER"), default=False)


@contextmanager
def cn_data_network_context(force_bypass: bool | None = None) -> Iterator[None]:
    """Thread-safe refcounted proxy bypass for third-party libs that read os.environ.

    First concurrent caller saves & clears proxy env vars; only the final exiting
    caller restores them, preventing interleaved threads from permanently wiping
    the user's system proxy settings.
    """
    global _PROXY_REFCOUNT, _PROXY_SAVED, _PROXY_SAVED_NO_PROXY

    should_bypass = bypass_proxy_for_cn_data() if force_bypass is None else force_bypass
    if not should_bypass:
        yield
        return

    with _PROXY_CTX_LOCK:
        if _PROXY_REFCOUNT == 0:
            _PROXY_SAVED = {k: os.environ.get(k) for k in PROXY_ENV_KEYS}
            _PROXY_SAVED_NO_PROXY = os.environ.get("NO_PROXY")
            for k in PROXY_ENV_KEYS:
                os.environ.pop(k, None)
            os.environ["NO_PROXY"] = "*"
        _PROXY_REFCOUNT += 1

    try:
        yield
    finally:
        with _PROXY_CTX_LOCK:
            _PROXY_REFCOUNT = max(0, _PROXY_REFCOUNT - 1)
            if _PROXY_REFCOUNT == 0:
                for k, v in _PROXY_SAVED.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
                if _PROXY_SAVED_NO_PROXY is None:
                    os.environ.pop("NO_PROXY", None)
                else:
                    os.environ["NO_PROXY"] = _PROXY_SAVED_NO_PROXY
                _PROXY_SAVED = {}
                _PROXY_SAVED_NO_PROXY = None
