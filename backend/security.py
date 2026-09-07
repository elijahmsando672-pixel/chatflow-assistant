"""Authentication and rate-limiting helpers for the deployment boundary.

The cloud API is designed so PyAutoGUI never runs on the server. The local
Windows agent and the dashboard authenticate with an operator-supplied API key
(`X-API-Key` or `Authorization: Bearer`). Both layers are controlled by
environment settings so local development stays frictionless:
  AUTH_REQUIRED=false            -> no key needed (dev, default)
  AUTH_REQUIRED=true + API_KEY   -> all /api/* calls require the key
  RATE_LIMIT_REQUESTS>0          -> simple in-memory sliding-window throttle
"""
from __future__ import annotations

import secrets
import threading
import time

from fastapi import HTTPException, Request

from backend import config

PUBLIC_PATHS = {"/api/health", "/api/config"}

# ── API key authentication ──────────────────────────────────────────────


def require_api_key(request: Request) -> None:
    """FastAPI dependency. No-op unless auth is enabled in settings."""
    settings = config.get_settings()
    if not settings.auth_required:
        return

    provided = _extract_key(request)
    if not provided or not secrets.compare_digest(provided, settings.api_key or ""):
        raise HTTPException(status_code=401, detail="Invalid or missing API key.")


def _extract_key(request: Request) -> str:
    header = request.headers.get("x-api-key", "")
    if header:
        return header.strip()
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


# ── Rate limiting ───────────────────────────────────────────────────────


class _SlidingWindowLimiter:
    """Minimal thread-safe in-memory limiter (single-process deployment).

    Not suitable for multi-worker setups (each worker keeps its own map); for
    those, prefer a shared store. Disabled when limit <= 0.
    """

    def __init__(self, limit: int, window_seconds: int) -> None:
        self.limit = limit
        self.window_seconds = max(window_seconds, 1)
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        window_start = now - self.window_seconds
        with self._lock:
            times = [t for t in self._hits.get(key, []) if t > window_start]
            if self.limit > 0 and len(times) >= self.limit:
                self._hits[key] = times
                retry = max(1, int(self.window_seconds - (now - times[0])))
                return False, retry
            times.append(now)
            self._hits[key] = times
            return True, 0


class _RateLimiter:
    """FastAPI dependency. No-op unless rate limiting is configured."""

    _instance = None
    _instance_key = None

    def __call__(self, request: Request) -> None:
        settings = config.get_settings()
        limit = settings.rate_limit_requests
        if limit <= 0:
            return
        key = f"{settings.rate_limit_requests}:{settings.rate_limit_window_seconds}"
        with threading.Lock():
            if self._instance is None or self._instance_key != key:
                self._instance = _SlidingWindowLimiter(limit, settings.rate_limit_window_seconds)
                self._instance_key = key
        identity = request.client.host if request.client else "unknown"
        allowed, retry = self._instance.allow(identity)
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail=f"Rate limit exceeded. Try again in {retry} seconds.",
                headers={"Retry-After": str(retry)},
            )


check_rate_limit = _RateLimiter()