"""Structured operational events. Never attach bodies, exception text or raw URLs."""
import json
import logging
import re
import time
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone

from starlette.datastructures import MutableHeaders

_request_id = ContextVar("request_id", default=None)
logger = logging.getLogger("adas_forge")
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())
    logger.setLevel(logging.INFO)
    logger.propagate = False

# Fields contain internal identifiers, fixed labels, enum values or measurements.
_FIELDS = {"method", "route", "status", "duration_ms", "node", "agent", "step", "attempt",
           "revision", "review_id", "decision", "phase", "category", "sqlite_code", "frames", "count"}


def event(name: str, level=logging.INFO, **fields):
    record = {"time": datetime.now(timezone.utc).isoformat(), "level": logging.getLevelName(level),
              "event": name, "request_id": _request_id.get()}
    for key, value in fields.items():
        if key in {"run_id", "video_id"}:
            if isinstance(value, str) and re.fullmatch("[a-f0-9]{32}|[a-f0-9]{8}", value):
                record[key] = value
        elif key in _FIELDS and isinstance(value, (int, float, str)):
            record[key] = value
    logger.log(level, json.dumps(record, separators=(",", ":")))


class RequestLog:
    """ASGI middleware keeps streaming responses intact. Generate IDs locally to avoid spoofing."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request_id = uuid.uuid4().hex
        token = _request_id.set(request_id)
        started = time.monotonic()
        status = 500

        async def respond(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, respond)
        except Exception:
            status = 500
            raise
        finally:
            route = getattr(scope.get("route"), "path", "unmatched")
            method = scope["method"]
            if method not in {"GET", "HEAD", "POST", "OPTIONS", "DELETE", "PUT", "PATCH"}:
                method = "OTHER"
            quiet = method == "GET" and route in {
                "/api/health", "/api/ready", "/api/runs/{run_id}", "/api/video/{video_id}"}
            if status >= 400 or not quiet:
                level = logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
                event("http.request", level, method=method, route=route, status=status,
                      duration_ms=round((time.monotonic() - started) * 1000, 1))
            _request_id.reset(token)
