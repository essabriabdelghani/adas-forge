from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.config import get_settings
from app.deps import get_container


@asynccontextmanager
async def lifespan(_: FastAPI):
    get_container()  # initialise DB, graphe, seed mémoire sémantique
    yield


app = FastAPI(title="ADAS-Forge API", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in get_settings().cors_origins.split(",")],
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(router)
