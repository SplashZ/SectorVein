"""SQLite & SQLAlchemy 2.0 database engine and session management."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import database_url_override

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "investment.db"


class Base(DeclarativeBase):
    pass


def get_database_url() -> str:
    env_url = database_url_override()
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
            if "topology_fingerprint" not in cols:
                conn.execute(text("ALTER TABLE themes ADD COLUMN topology_fingerprint VARCHAR(64)"))
            if "topology_updated_at" not in cols:
                conn.execute(text("ALTER TABLE themes ADD COLUMN topology_updated_at DATETIME"))
            if "last_topology_check_at" not in cols:
                conn.execute(text("ALTER TABLE themes ADD COLUMN last_topology_check_at DATETIME"))
            conn.execute(
                text(
                    "UPDATE themes SET topology_updated_at = COALESCE(updated_at, created_at) "
                    "WHERE topology_updated_at IS NULL"
                )
            )
            conn.execute(
                text(
                    "UPDATE themes SET external_code = '0018' "
                    "WHERE slug = 'huawei-ascend' AND (external_code IS NULL OR external_code = '')"
                )
            )

        ms_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(market_snapshots)")).fetchall()}
        if ms_cols:
            ms_migrations = [
                ("turnover_rate", "ALTER TABLE market_snapshots ADD COLUMN turnover_rate FLOAT"),
                ("amount", "ALTER TABLE market_snapshots ADD COLUMN amount FLOAT"),
                ("circ_mv", "ALTER TABLE market_snapshots ADD COLUMN circ_mv FLOAT"),
                ("main_net_inflow", "ALTER TABLE market_snapshots ADD COLUMN main_net_inflow FLOAT"),
                ("provider_timestamp", "ALTER TABLE market_snapshots ADD COLUMN provider_timestamp VARCHAR(40)"),
                ("is_stale", "ALTER TABLE market_snapshots ADD COLUMN is_stale BOOLEAN NOT NULL DEFAULT 0"),
                ("fallback_from", "ALTER TABLE market_snapshots ADD COLUMN fallback_from VARCHAR(40)"),
            ]
            for col_name, ddl in ms_migrations:
                if col_name not in ms_cols:
                    conn.execute(text(ddl))

        te_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(theme_entities)")).fetchall()}
        if te_cols:
            if "manual_fields_json" not in te_cols:
                conn.execute(
                    text("ALTER TABLE theme_entities ADD COLUMN manual_fields_json TEXT NOT NULL DEFAULT '[]'")
                )
            if "origin_source" not in te_cols:
                conn.execute(
                    text("ALTER TABLE theme_entities ADD COLUMN origin_source VARCHAR(24) NOT NULL DEFAULT 'SEED'")
                )
                conn.execute(
                    text(
                        "UPDATE theme_entities SET origin_source = 'AUTO_EM' "
                        "WHERE theme_id IN ("
                        "SELECT id FROM themes WHERE source_type = 'AUTO' "
                        "AND lower(COALESCE(external_code, '')) LIKE 'em:%'"
                        ")"
                    )
                )
                conn.execute(
                    text(
                        "UPDATE theme_entities SET origin_source = 'AUTO_JYS' "
                        "WHERE theme_id IN ("
                        "SELECT id FROM themes WHERE source_type = 'AUTO' "
                        "AND lower(COALESCE(external_code, '')) NOT LIKE 'em:%'"
                        ")"
                    )
                )
            if "last_seen_in_source_at" not in te_cols:
                conn.execute(text("ALTER TABLE theme_entities ADD COLUMN last_seen_in_source_at DATETIME"))
            if "health_status" not in te_cols:
                conn.execute(
                    text("ALTER TABLE theme_entities ADD COLUMN health_status VARCHAR(20) NOT NULL DEFAULT 'HEALTHY'")
                )
            if "health_reasons_json" not in te_cols:
                conn.execute(
                    text("ALTER TABLE theme_entities ADD COLUMN health_reasons_json TEXT NOT NULL DEFAULT '[]'")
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
