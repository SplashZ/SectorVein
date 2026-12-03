"""FastAPI application entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .database import SessionLocal, get_db, init_db
from .models import Entity, Theme
from .routers import themes as themes_router
from .schemas import HealthOut
from .seed_loader import DEFAULT_SEED_PATH, load_seed_file

APP_VERSION = "0.1.0-m1"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    if DEFAULT_SEED_PATH.exists():
        with SessionLocal() as db:
            load_seed_file(db, DEFAULT_SEED_PATH, skip_if_exists=True)
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="Supply Chain Investment Research Workbench API",
        version=APP_VERSION,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health", response_model=HealthOut, tags=["system"])
    def health_check(db: Session = Depends(get_db)) -> HealthOut:
        themes_count = db.scalar(select(func.count(Theme.id))) or 0
        entities_count = db.scalar(select(func.count(Entity.id))) or 0
        return HealthOut(
            status="ok",
            version=APP_VERSION,
            themes_count=themes_count,
            entities_count=entities_count,
        )

    app.include_router(themes_router.router)
    return app


app = create_app()
