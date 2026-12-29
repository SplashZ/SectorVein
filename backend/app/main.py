"""FastAPI application entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager
import logging

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import enable_scheduler
from .database import SessionLocal, get_db, init_db
from .models import Entity, Theme
from .routers import ai_audit as ai_audit_router
from .routers import catalog as catalog_router
from .routers import comps as comps_router
from .routers import imports as imports_router
from .routers import intel as intel_router
from .routers import mutations as mutations_router
from .routers import sync as sync_router
from .routers import tasks as tasks_router
from .routers import theses as theses_router
from .routers import themes as themes_router
from .routers import topology as topology_router
from .schemas import HealthOut
from .seed_loader import load_all_seed_files
from .services.catalog_service import ensure_catalog_fresh_async
from .services.sync_service import sync_market_snapshots
from .services.task_manager import recover_interrupted_tasks

APP_VERSION = "1.7.0-m11"
logger = logging.getLogger(__name__)


def _scheduled_market_sync() -> None:
    with SessionLocal() as db:
        result = sync_market_snapshots(db)
        logger.info("Scheduled market sync finished: %s (%s)", result.status, result.message)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    with SessionLocal() as db:
        load_all_seed_files(db, skip_if_exists=True)
        recovered = recover_interrupted_tasks(db)
        if recovered > 0:
            logger.warning("Recovered %d interrupted background sync task(s) from previous run", recovered)
    ensure_catalog_fresh_async()

    scheduler = None
    if enable_scheduler():
        from apscheduler.schedulers.background import BackgroundScheduler

        scheduler = BackgroundScheduler(timezone="Asia/Shanghai")
        scheduler.add_job(
            _scheduled_market_sync,
            trigger="cron",
            day_of_week="mon-fri",
            hour=15,
            minute=35,
            id="daily_market_sync",
            replace_existing=True,
        )
        scheduler.start()
        logger.info("APScheduler started (post-close market sync at 15:35 CST)")

    try:
        yield
    finally:
        if scheduler is not None:
            scheduler.shutdown(wait=False)


def create_app() -> FastAPI:
    app = FastAPI(
        title="SectorVein API",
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
        allow_origin_regex=r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$",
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

    app.include_router(catalog_router.router)
    app.include_router(themes_router.router)
    app.include_router(topology_router.router)
    app.include_router(comps_router.router)
    app.include_router(theses_router.router)
    app.include_router(ai_audit_router.router)
    app.include_router(intel_router.router)
    app.include_router(imports_router.router)
    app.include_router(sync_router.router)
    app.include_router(tasks_router.router)
    app.include_router(mutations_router.router)
    return app


app = create_app()
