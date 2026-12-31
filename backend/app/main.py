import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import install_handlers
from app.api.routes import router
from app.config import get_settings
from app.deps import get_container, set_container
from app.observability import RequestLog, event


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        container = await asyncio.to_thread(get_container)
    except Exception as exc:
        event("service.start_failed", logging.ERROR, category=type(exc).__name__,
              sqlite_code=getattr(exc, "sqlite_errorcode", None))
        raise
    event("service.started")
    try:
        yield
    finally:
        try:
            if await asyncio.to_thread(container.close):
                event("service.stopped")
            else:
                event("service.drain_timeout", logging.WARNING)
        finally:
            set_container(None)


app = FastAPI(title="ADAS-Forge API", version="0.1.0", lifespan=lifespan)
app.add_middleware(RequestLog)
# Added last, so it wraps every other layer and error responses keep their CORS headers.
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in get_settings().cors_origins.split(",")],
                   allow_methods=["*"], allow_headers=["*"], expose_headers=["X-Request-ID"])
install_handlers(app)
app.include_router(router)
