"""SQLite & SQLAlchemy 2.0 database engine and session management."""

from __future__ import annotations

from collections.abc import Generator
import os
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "investment.db"


class Base(DeclarativeBase):
    pass


def get_database_url() -> str:
    env_url = os.getenv("DATABASE_URL")
    if env_url:
        return env_url
    DEFAULT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"


def create_db_engine(database_url: str | None = None):
    url = database_url or get_database_url()
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    engine = create_engine(url, connect_args=connect_args, future=True)

    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=15000")
            if ":memory:" not in url:
                cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()

    return engine


engine = create_db_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def _run_lightweight_migrations(target_engine) -> None:
    """Idempotently add new columns to existing SQLite tables so upgrade never drops cached data."""
    if not str(target_engine.url).startswith("sqlite"):
        return
    with target_engine.begin() as conn:
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(themes)")).fetchall()}
        if cols:
            if "source_type" not in cols:
                conn.execute(text("ALTER TABLE themes ADD COLUMN source_type VARCHAR(24) NOT NULL DEFAULT 'CURATED'"))
            if "external_code" not in cols:
                conn.execute(text("ALTER TABLE themes ADD COLUMN external_code VARCHAR(40)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_themes_external_code ON themes (external_code)"))
            conn.execute(
                text(
                    "UPDATE themes SET external_code = '0018' "
                    "WHERE slug = 'huawei-ascend' AND (external_code IS NULL OR external_code = '')"
                )
            )


def init_db(target_engine=None) -> None:
    from . import models  # noqa: F401

    eng = target_engine or engine
    Base.metadata.create_all(bind=eng)
    _run_lightweight_migrations(eng)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
