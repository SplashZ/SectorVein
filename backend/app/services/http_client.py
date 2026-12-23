"""Resilient HTTP client layer: per-host throttle, 3-state circuit breaker, session pool & diagnostics.

Design highlights:
- HostThrottle: enforces per-host minimum spacing + random jitter without holding lock during sleep,
  and respects caller deadlines.
- CircuitBreaker: CLOSED -> OPEN -> HALF_OPEN (single probe) state machine isolated per host bucket.
- Session pool: keyed by (host_key, trust_env) so CN finance requests bypass system proxy cleanly via
  session.trust_env = False without mutating process-global os.environ.
- datacenter_rejection(): distinguishes Eastmoney HTTP 200 empty results (code=9201) from true API
  rejections (code=9501 or unknown errors).
- ProviderRun diagnostics: bounded ring buffer with secret/path redaction for /api/system/diagnostics.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import logging
import random
import re
import threading
import time
from typing import Any

import requests

from ..config import (
    bypass_proxy_for_cn_data,
    eastmoney_min_interval_seconds,
    provider_cb_cooldown_seconds,
    provider_cb_failure_threshold,
    ths_min_interval_seconds,
)

logger = logging.getLogger(__name__)

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

_JITTER_MAX_S = 0.25

# Diagnostic sanitization patterns (redact credentials, URLs with tokens, and absolute local paths)
_REDACTION_RULES: tuple[tuple[re.Pattern[str], Any], ...] = (
    (
        re.compile(r"(?i)\b(authorization)\s*[:=]\s*(?:(?:Bearer|Basic|Token)\s+)?[^\s,&;]+"),
        lambda m: f"{m.group(1)}=<redacted>",
    ),
    (
        re.compile(r"(https?://)([^/\s:@]+):([^@\s/]+)@"),
        r"\1<redacted>:<redacted>@",
    ),
    (
        re.compile(r"https?://[^\s]+?(?:token|api[_-]?key|secret|webhook)[^\s]*", re.IGNORECASE),
        "<redacted-url>",
    ),
    (
        re.compile(
            r"(?i)\b([A-Z0-9_]*?(?:api[_-]?key|access[_-]?token|token|secret|password|passwd|cookie))\s*[:=]\s*([^\s,&;\"']+)"
        ),
        lambda m: f"{m.group(1)}=<redacted>",
    ),
    (
        re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+"),
        "Bearer <redacted>",
    ),
    (
        re.compile(r"(?<![\w:/.-])(?:/(?:home|Users|root|var|tmp|opt|etc)/[^\s,;]+|[A-Za-z]:\\[^\s,;]+)"),
        "<redacted-path>",
    ),
)


def sanitize_diagnostic_text(value: Any, *, max_length: int = 240) -> str:
    """Return a compact, redacted diagnostic string safe for API/UI/logs."""
    if value is None:
        return ""
    text = " ".join(str(value).split())
    if not text:
        return ""
    for pattern, replacement in _REDACTION_RULES:
        text = pattern.sub(replacement, text)
    if len(text) > max_length:
        return f"{text[:max_length].rstrip()}..."
    return text


class CircuitBreakerOpenError(RuntimeError):
    """Raised when a host's circuit breaker is currently OPEN or probe slot is busy."""

    def __init__(self, host_key: str, retry_after_seconds: float) -> None:
        self.host_key = host_key
        self.retry_after_seconds = max(0.0, retry_after_seconds)
        super().__init__(
            f"Provider bucket '{host_key}' circuit is open (retry after {self.retry_after_seconds:.0f}s)"
        )


class HostThrottle:
    """Process-wide minimum-spacing gate keyed by host bucket."""

    def __init__(self, *, jitter_max_s: float = _JITTER_MAX_S) -> None:
        self._last: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()
        self._last_sweep: float = 0.0
        self._jitter_max_s = max(0.0, jitter_max_s)

    def _sweep_stale_locked(self, now: float) -> None:
        stale = [k for k, (fire_at, interval) in self._last.items() if fire_at + interval < now]
        for k in stale:
            del self._last[k]

    def wait(
        self,
        bucket: str,
        min_interval: float,
        *,
        deadline: float | None = None,
    ) -> float:
        """Reserve a fire slot for ``bucket`` and sleep outside lock. Returns seconds slept."""
        if min_interval <= 0:
            return 0.0
        with self._lock:
            now = time.monotonic()
            if now - self._last_sweep >= 60.0:
                self._sweep_stale_locked(now)
                self._last_sweep = now

            entry = self._last.get(bucket)
            last = entry[0] if entry is not None else None
            if last is None or now >= last + min_interval:
                fire_at = now
            else:
                jitter = random.uniform(0.0, self._jitter_max_s) if self._jitter_max_s > 0 else 0.0
                fire_at = last + min_interval + jitter

            if deadline is not None and fire_at >= deadline - 0.05:
                raise TimeoutError(f"Throttle wait for '{bucket}' exceeds request deadline")
            self._last[bucket] = (fire_at, min_interval)

        sleep_for = fire_at - time.monotonic()
        if sleep_for > 0:
            time.sleep(sleep_for)
            return sleep_for
        return 0.0

    def reset(self) -> None:
        with self._lock:
            self._last.clear()
            self._last_sweep = 0.0


class CircuitBreaker:
    """Three-state circuit breaker: CLOSED -> OPEN -> HALF_OPEN (single probe)."""

    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"

    def __init__(
        self,
        name: str,
        *,
        failure_threshold: int | None = None,
        cooldown_seconds: float | None = None,
    ) -> None:
        self.name = name
        self._failure_threshold = failure_threshold
        self._cooldown_seconds = cooldown_seconds
        self._lock = threading.Lock()
        self._state: str = self.CLOSED
        self._consecutive_failures: int = 0
        self._opened_at: float | None = None
        self._half_open_in_flight: bool = False
        self._last_error: str | None = None
        self._total_success: int = 0
        self._total_failure: int = 0

    @property
    def failure_threshold(self) -> int:
        return self._failure_threshold if self._failure_threshold is not None else provider_cb_failure_threshold()

    @property
    def cooldown_seconds(self) -> float:
        return self._cooldown_seconds if self._cooldown_seconds is not None else provider_cb_cooldown_seconds()

    def allow_request(self, *, now: float | None = None) -> bool:
        """Check whether a call may proceed; reserves the single HALF_OPEN probe slot."""
        ts = time.monotonic() if now is None else now
        with self._lock:
            if self._state == self.CLOSED:
                return True
            if self._state == self.OPEN:
                elapsed = ts - (self._opened_at or ts)
                if elapsed >= self.cooldown_seconds:
                    self._state = self.HALF_OPEN
                    self._half_open_in_flight = True
                    return True
                return False
            # HALF_OPEN: allow only one concurrent probe
            if not self._half_open_in_flight:
                self._half_open_in_flight = True
                return True
            return False

    def retry_after_seconds(self, *, now: float | None = None) -> float:
        ts = time.monotonic() if now is None else now
        with self._lock:
            if self._state != self.OPEN or self._opened_at is None:
                return 0.0
            return max(0.0, self.cooldown_seconds - (ts - self._opened_at))

    def record_success(self) -> None:
        with self._lock:
            self._state = self.CLOSED
            self._consecutive_failures = 0
            self._opened_at = None
            self._half_open_in_flight = False
            self._last_error = None
            self._total_success += 1

    def record_failure(self, error_text: str = "", *, force_open: bool = False, now: float | None = None) -> None:
        ts = time.monotonic() if now is None else now
        with self._lock:
            self._total_failure += 1
            self._last_error = sanitize_diagnostic_text(error_text, max_length=160) or self._last_error
            if self._state == self.HALF_OPEN:
                self._state = self.OPEN
                self._opened_at = ts
                self._half_open_in_flight = False
                self._consecutive_failures = max(self._consecutive_failures + 1, self.failure_threshold)
                return

            self._consecutive_failures += 1
            if force_open or self._consecutive_failures >= self.failure_threshold:
                self._state = self.OPEN
                self._opened_at = ts
                self._half_open_in_flight = False

    def snapshot(self, *, now: float | None = None) -> dict[str, Any]:
        ts = time.monotonic() if now is None else now
        with self._lock:
            effective_state = self._state
            retry_after = 0.0
            if self._state == self.OPEN and self._opened_at is not None:
                remaining = self.cooldown_seconds - (ts - self._opened_at)
                if remaining <= 0:
                    effective_state = self.HALF_OPEN
                else:
                    retry_after = round(remaining, 1)
            return {
                "host_key": self.name,
                "state": effective_state,
                "consecutive_failures": self._consecutive_failures,
                "retry_after_seconds": retry_after,
                "total_success": self._total_success,
                "total_failure": self._total_failure,
                "last_error": self._last_error,
            }

    def reset(self) -> None:
        with self._lock:
            self._state = self.CLOSED
            self._consecutive_failures = 0
            self._opened_at = None
            self._half_open_in_flight = False
            self._last_error = None


@dataclass(slots=True)
class ProviderRunRecord:
    host_key: str
    operation: str
    success: bool
    latency_ms: int
    error_type: str | None
    error_message: str | None
    timestamp: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "host_key": self.host_key,
            "operation": self.operation,
            "success": self.success,
            "latency_ms": self.latency_ms,
            "error_type": self.error_type,
            "error_message": self.error_message,
            "timestamp": self.timestamp,
        }


# Process-wide registries
_THROTTLE = HostThrottle()
_BREAKERS_LOCK = threading.Lock()
_BREAKERS: dict[str, CircuitBreaker] = {}
_SESSIONS_LOCK = threading.Lock()
_SESSIONS: dict[tuple[str, bool], requests.Session] = {}
_RUNS_LOCK = threading.Lock()
_RECENT_RUNS: deque[ProviderRunRecord] = deque(maxlen=60)


def get_circuit_breaker(host_key: str) -> CircuitBreaker:
    with _BREAKERS_LOCK:
        cb = _BREAKERS.get(host_key)
        if cb is None:
            cb = CircuitBreaker(host_key)
            _BREAKERS[host_key] = cb
        return cb


def get_all_circuit_breaker_states() -> list[dict[str, Any]]:
    with _BREAKERS_LOCK:
        breakers = list(_BREAKERS.values())
    return [cb.snapshot() for cb in sorted(breakers, key=lambda b: b.name)]


def record_provider_run(
    *,
    host_key: str,
    operation: str,
    success: bool,
    latency_ms: int,
    error: Exception | str | None = None,
) -> None:
    err_type: str | None = None
    err_msg: str | None = None
    if error is not None:
        if isinstance(error, Exception):
            err_type = type(error).__name__
            err_msg = sanitize_diagnostic_text(str(error), max_length=180)
        else:
            err_type = "Error"
            err_msg = sanitize_diagnostic_text(error, max_length=180)

    rec = ProviderRunRecord(
        host_key=host_key,
        operation=operation,
        success=success,
        latency_ms=max(0, int(latency_ms)),
        error_type=err_type,
        error_message=err_msg,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
    with _RUNS_LOCK:
        _RECENT_RUNS.appendleft(rec)


def get_recent_provider_runs(limit: int = 25) -> list[dict[str, Any]]:
    with _RUNS_LOCK:
        items = list(_RECENT_RUNS)[: max(1, min(limit, 60))]
    return [r.to_dict() for r in items]


def reset_http_runtime_state() -> None:
    """Reset throttles, circuit breakers, and diagnostics (for unit tests)."""
    _THROTTLE.reset()
    with _BREAKERS_LOCK:
        for cb in _BREAKERS.values():
            cb.reset()
        _BREAKERS.clear()
    with _RUNS_LOCK:
        _RECENT_RUNS.clear()


def _session_for(host_key: str, *, trust_env: bool) -> requests.Session:
    key = (host_key, trust_env)
    with _SESSIONS_LOCK:
        sess = _SESSIONS.get(key)
        if sess is None:
            sess = requests.Session()
            sess.trust_env = trust_env
            _SESSIONS[key] = sess
        return sess


def default_min_interval_for(host_key: str) -> float:
    if host_key.startswith("eastmoney"):
        return eastmoney_min_interval_seconds()
    if host_key.startswith("ths"):
        return ths_min_interval_seconds()
    if host_key in {"tencent_qt", "sina_hq"}:
        return 0.15
    return 0.3


def decode_jsonp_body(text: str) -> Any:
    """Decode plain JSON or JSONP ``callback(...)`` response body."""
    stripped = (text or "").strip()
    if not stripped:
        return None
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass
    start = stripped.find("(")
    end = stripped.rfind(")")
    if start != -1 and end > start:
        inner = stripped[start + 1 : end].strip()
        try:
            return json.loads(inner)
        except json.JSONDecodeError:
            return None
    return None


def datacenter_rejection(payload: Any) -> str | None:
    """Distinguish Eastmoney datacenter empty answers (9201) from real API rejections (9501 etc.).

    Returns None when the query was accepted (including legitimate empty results);
    returns a diagnostic error string when Eastmoney rejected the query.
    """
    if not isinstance(payload, dict) or payload.get("success") is not False:
        return None
    code = payload.get("code")
    raw_msg = payload.get("message")
    message = raw_msg.strip() if isinstance(raw_msg, str) else ""
    if message == "返回数据为空" and code in (9201, None):
        return None
    if not message:
        message = "request rejected without a message"
    return f"code={code} message={message}" if code is not None else message


def _is_rate_limit_exception(exc: Exception) -> bool:
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        if exc.response.status_code in {403, 429}:
            return True
    msg = str(exc)
    return "RateLimit" in type(exc).__name__ or "限流" in msg or "429" in msg


def throttled_get(
    url: str,
    *,
    host_key: str,
    operation: str = "http_get",
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float | tuple[float, float] = (5.0, 10.0),
    min_interval: float | None = None,
    deadline: float | None = None,
    bypass_proxy: bool | None = None,
) -> requests.Response:
    """Issue a throttled, circuit-breaker-guarded GET using a per-host Session."""
    cb = get_circuit_breaker(host_key)
    if not cb.allow_request():
        err = CircuitBreakerOpenError(host_key, cb.retry_after_seconds())
        record_provider_run(host_key=host_key, operation=operation, success=False, latency_ms=0, error=err)
        raise err

    spacing = default_min_interval_for(host_key) if min_interval is None else max(0.0, min_interval)
    _THROTTLE.wait(host_key, spacing, deadline=deadline)

    effective_timeout = timeout
    if deadline is not None:
        remaining = deadline - time.monotonic() - 0.05
        if remaining <= 0:
            err = TimeoutError(f"Request deadline expired before calling {host_key}")
            cb.record_failure(str(err))
            record_provider_run(host_key=host_key, operation=operation, success=False, latency_ms=0, error=err)
            raise err
        if isinstance(timeout, tuple):
            effective_timeout = (min(timeout[0], remaining), min(timeout[1], remaining))
        else:
            effective_timeout = min(timeout, remaining)

    should_bypass = bypass_proxy_for_cn_data() if bypass_proxy is None else bypass_proxy
    session = _session_for(host_key, trust_env=not should_bypass)

    merged_headers = {"User-Agent": DEFAULT_USER_AGENT}
    if headers:
        merged_headers.update(headers)

    t0 = time.monotonic()
    try:
        resp = session.get(url, params=params, headers=merged_headers, timeout=effective_timeout)
        resp.raise_for_status()
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        cb.record_failure(str(exc), force_open=_is_rate_limit_exception(exc))
        record_provider_run(
            host_key=host_key,
            operation=operation,
            success=False,
            latency_ms=elapsed_ms,
            error=exc,
        )
        raise

    elapsed_ms = int((time.monotonic() - t0) * 1000)
    cb.record_success()
    record_provider_run(host_key=host_key, operation=operation, success=True, latency_ms=elapsed_ms)
    return resp


def throttled_get_json(
    url: str,
    *,
    host_key: str,
    operation: str = "http_get_json",
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float | tuple[float, float] = (5.0, 10.0),
    min_interval: float | None = None,
    deadline: float | None = None,
    bypass_proxy: bool | None = None,
    check_datacenter: bool = False,
) -> Any:
    """Issue a throttled GET and parse JSON/JSONP, optionally rejecting Eastmoney datacenter errors."""
    resp = throttled_get(
        url,
        host_key=host_key,
        operation=operation,
        params=params,
        headers=headers,
        timeout=timeout,
        min_interval=min_interval,
        deadline=deadline,
        bypass_proxy=bypass_proxy,
    )
    payload = decode_jsonp_body(resp.text)
    if payload is None:
        raise ValueError(f"Non-JSON response from {host_key} ({operation})")
    if check_datacenter:
        rejection = datacenter_rejection(payload)
        if rejection is not None:
            cb = get_circuit_breaker(host_key)
            cb.record_failure(rejection)
            raise RuntimeError(f"Eastmoney datacenter rejected {operation}: {rejection}")
    return payload
