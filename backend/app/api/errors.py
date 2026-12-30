"""HTTP boundaries. Keep legacy detail strings, dictionaries and validation lists."""
import errno
import logging
import sqlite3

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.datasets import DatasetError
from app.engineering import RunConflict, RunNotFound
from app.observability import event
from app.vision.service import VideoNotFound
from app.workers import ServiceStopping

_CODES = {
    400: "bad_request", 403: "forbidden", 404: "not_found", 405: "method_not_allowed",
    409: "conflict", 413: "too_large", 415: "unsupported_media_type", 422: "invalid_input",
    503: "unavailable", 507: "storage_full",
}


def problem(status, detail, headers=None):
    return JSONResponse({"detail": detail, "code": _CODES.get(status, "http_error")},
                        status_code=status, headers=headers)


def install_handlers(app: FastAPI):
    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return problem(exc.status_code, exc.detail, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        # FastAPI's default includes the submitted input, sometimes the whole body.
        return problem(422, [{k: e[k] for k in ("loc", "msg", "type")} for e in exc.errors()])

    @app.exception_handler(RunNotFound)
    async def missing_run(request: Request, exc: RunNotFound):
        return problem(404, "Unknown run")

    @app.exception_handler(VideoNotFound)
    async def missing_video(request: Request, exc: VideoNotFound):
        return problem(404, "Unknown video or clip")

    @app.exception_handler(DatasetError)
    @app.exception_handler(RunConflict)
    async def conflict(request: Request, exc: RunConflict | DatasetError):
        return problem(409, str(exc))

    @app.exception_handler(ServiceStopping)
    async def stopping(request: Request, exc: ServiceStopping):
        return problem(503, "Service is shutting down.")

    @app.exception_handler(OSError)
    @app.exception_handler(sqlite3.Error)
    async def storage_error(request: Request, exc: Exception):
        event("storage.error", logging.ERROR, category=type(exc).__name__,
              sqlite_code=getattr(exc, "sqlite_errorcode", None))
        if getattr(exc, "errno", None) == errno.ENOSPC or getattr(exc, "sqlite_errorcode", None) == sqlite3.SQLITE_FULL:
            return problem(507, "Storage is full.")
        return problem(503, "Storage unavailable. Check service readiness.")
