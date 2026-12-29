"""SQLAlchemy 2.0 ORM models matching docs/SPEC.md multi-theme decoupled schema."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Theme(Base):
    __tablename__ = "themes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    core_entity_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("entities.id", ondelete="SET NULL"), nullable=True
    )
    catalyst_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source_type: Mapped[str] = mapped_column(String(24), default="CURATED", nullable=False)  # CURATED | AUTO
    external_code: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    topology_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    topology_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=True)
    last_topology_check_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    layers: Mapped[list[ThemeLayer]] = relationship(
        back_populates="theme", cascade="all, delete-orphan", order_by="ThemeLayer.sort_order"
    )
    theme_entities: Mapped[list[ThemeEntity]] = relationship(
        back_populates="theme", cascade="all, delete-orphan"
    )
    relations: Mapped[list[ThemeRelation]] = relationship(
        back_populates="theme", cascade="all, delete-orphan"
    )


class ThemeLayer(Base):
    __tablename__ = "theme_layers"
    __table_args__ = (UniqueConstraint("theme_id", "code", name="uq_theme_layer_code"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    theme_id: Mapped[int] = mapped_column(Integer, ForeignKey("themes.id", ondelete="CASCADE"), nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    theme: Mapped[Theme] = relationship(back_populates="layers")


class Entity(Base):
    __tablename__ = "entities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_type: Mapped[str] = mapped_column(String(20), nullable=False)  # CORE_ANCHOR | A_SHARE | UNLISTED
    stock_code: Mapped[str | None] = mapped_column(String(16), unique=True, nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    industry: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    theme_memberships: Mapped[list[ThemeEntity]] = relationship(
        back_populates="entity", cascade="all, delete-orphan"
    )
    market_snapshots: Mapped[list[MarketSnapshot]] = relationship(
        back_populates="entity", cascade="all, delete-orphan", order_by="MarketSnapshot.trade_date.desc()"
    )
    financial_reports: Mapped[list[FinancialReport]] = relationship(
        back_populates="entity", cascade="all, delete-orphan"
    )


class ThemeEntity(Base):
    __tablename__ = "theme_entities"
    __table_args__ = (UniqueConstraint("theme_id", "entity_id", name="uq_theme_entity"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    theme_id: Mapped[int] = mapped_column(Integer, ForeignKey("themes.id", ondelete="CASCADE"), nullable=False)
    entity_id: Mapped[int] = mapped_column(Integer, ForeignKey("entities.id", ondelete="CASCADE"), nullable=False)
    layer_id: Mapped[int] = mapped_column(Integer, ForeignKey("theme_layers.id", ondelete="RESTRICT"), nullable=False)
    sub_segment: Mapped[str] = mapped_column(String(80), nullable=False)
    relation_tier: Mapped[str] = mapped_column(String(20), nullable=False)  # CORE | DIRECT | INDIRECT | EQUITY
    status_tier: Mapped[str] = mapped_column(String(20), default="KEY_PLAYER", nullable=False)  # CORE_LEADER | KEY_PLAYER | ELASTIC
    credibility: Mapped[str] = mapped_column(String(20), default="HIGH", nullable=False)  # CONFIRMED | HIGH | UNVERIFIED
    moat_tags_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    tech_barrier_md: Mapped[str] = mapped_column(Text, default="", nullable=False)
    revenue_exposure: Mapped[str] = mapped_column(Text, default="", nullable=False)
    jys_logic: Mapped[str | None] = mapped_column(Text, nullable=True)
    jys_exaggerated_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    manual_fields_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    origin_source: Mapped[str] = mapped_column(String(24), default="SEED", nullable=False)  # SEED | AUTO_JYS | AUTO_EM | MANUAL
    last_seen_in_source_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    health_status: Mapped[str] = mapped_column(String(20), default="HEALTHY", nullable=False)  # HEALTHY | WATCH | STALE | VERIFIED_KEEP
    health_reasons_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    pos_x: Mapped[float | None] = mapped_column(Float, nullable=True)
    pos_y: Mapped[float | None] = mapped_column(Float, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    theme: Mapped[Theme] = relationship(back_populates="theme_entities")
    entity: Mapped[Entity] = relationship(back_populates="theme_memberships")
    layer: Mapped[ThemeLayer] = relationship()
    products: Mapped[list[SuppliedProduct]] = relationship(
        back_populates="theme_entity", cascade="all, delete-orphan"
    )
    evidences: Mapped[list[ResearchEvidence]] = relationship(
        back_populates="theme_entity", cascade="all, delete-orphan"
    )


class SuppliedProduct(Base):
    __tablename__ = "supplied_products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    theme_entity_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("theme_entities.id", ondelete="CASCADE"), nullable=False
    )
    product_name: Mapped[str] = mapped_column(String(160), nullable=False)
    target_customer: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    market_share: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)

    theme_entity: Mapped[ThemeEntity] = relationship(back_populates="products")


class ThemeRelation(Base):
    __tablename__ = "theme_relations"
    __table_args__ = (
        UniqueConstraint("theme_id", "source_entity_id", "target_entity_id", "relation_type", name="uq_theme_relation"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    theme_id: Mapped[int] = mapped_column(Integer, ForeignKey("themes.id", ondelete="CASCADE"), nullable=False)
    source_entity_id: Mapped[int] = mapped_column(Integer, ForeignKey("entities.id", ondelete="CASCADE"), nullable=False)
    target_entity_id: Mapped[int] = mapped_column(Integer, ForeignKey("entities.id", ondelete="CASCADE"), nullable=False)
    relation_type: Mapped[str] = mapped_column(String(30), nullable=False)  # DIRECT_SUPPLY | INDIRECT_SUPPLY | EQUITY | ECOSYSTEM
    edge_label: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    strength: Mapped[str] = mapped_column(String(20), default="NORMAL", nullable=False)  # CORE | NORMAL

    theme: Mapped[Theme] = relationship(back_populates="relations")


class ResearchEvidence(Base):
    __tablename__ = "research_evidences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    theme_entity_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("theme_entities.id", ondelete="CASCADE"), nullable=False
    )
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    excerpt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    published_date: Mapped[str | None] = mapped_column(String(20), nullable=True)

    theme_entity: Mapped[ThemeEntity] = relationship(back_populates="evidences")


class MarketSnapshot(Base):
    __tablename__ = "market_snapshots"
    __table_args__ = (UniqueConstraint("entity_id", "trade_date", name="uq_market_snapshot_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_id: Mapped[int] = mapped_column(Integer, ForeignKey("entities.id", ondelete="CASCADE"), nullable=False)
    trade_date: Mapped[str] = mapped_column(String(20), nullable=False)
    close_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    pct_chg: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_mv: Mapped[float | None] = mapped_column(Float, nullable=True)
    pe_ttm: Mapped[float | None] = mapped_column(Float, nullable=True)
    pb: Mapped[float | None] = mapped_column(Float, nullable=True)
    turnover_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    circ_mv: Mapped[float | None] = mapped_column(Float, nullable=True)
    main_net_inflow: Mapped[float | None] = mapped_column(Float, nullable=True)
    provider_timestamp: Mapped[str | None] = mapped_column(String(40), nullable=True)
    is_stale: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    fallback_from: Mapped[str | None] = mapped_column(String(40), nullable=True)
    data_source: Mapped[str] = mapped_column(String(40), default="akshare_em", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    entity: Mapped[Entity] = relationship(back_populates="market_snapshots")


class FinancialReport(Base):
    __tablename__ = "financial_reports"
    __table_args__ = (
        UniqueConstraint("entity_id", "report_period", "period_type", name="uq_financial_report_period"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_id: Mapped[int] = mapped_column(Integer, ForeignKey("entities.id", ondelete="CASCADE"), nullable=False)
    report_period: Mapped[str] = mapped_column(String(20), nullable=False)
    period_type: Mapped[str] = mapped_column(String(16), nullable=False)  # QUARTER | ANNUAL
    revenue: Mapped[float | None] = mapped_column(Float, nullable=True)
    revenue_yoy: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_profit: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_profit_yoy: Mapped[float | None] = mapped_column(Float, nullable=True)
    gross_margin: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_margin: Mapped[float | None] = mapped_column(Float, nullable=True)
    rd_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    roe: Mapped[float | None] = mapped_column(Float, nullable=True)
    manual_override: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    data_source: Mapped[str] = mapped_column(String(40), default="akshare_em", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    entity: Mapped[Entity] = relationship(back_populates="financial_reports")


class SyncLog(Base):
    __tablename__ = "sync_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sync_type: Mapped[str] = mapped_column(String(24), nullable=False)  # MARKET | FINANCIALS | JYS_IMPORT
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # SUCCESS | PARTIAL | FAILED
    total_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    success_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_items_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    provider_used: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    message: Mapped[str] = mapped_column(Text, default="", nullable=False)


class SectorCatalog(Base):
    """Multi-channel fused sector/concept directory cached locally in SQLite."""

    __tablename__ = "sector_catalog"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    normalized_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(24), default="CONCEPT", nullable=False)  # INDUSTRY | CONCEPT | HOT | FORWARD | DISCOVERED
    is_hot: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    hot_rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    external_code: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    stock_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="AVAILABLE", nullable=False)  # AVAILABLE | UNSUPPORTED
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class SectorSearchCache(Base):
    """Persistent positive/negative 10-minute TTL cache for preflight lookups."""

    __tablename__ = "sector_search_cache"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    normalized_query: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    raw_query: Mapped[str] = mapped_column(String(120), nullable=False)
    has_results: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    candidates_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class CatalogMeta(Base):
    """Lightweight key-value metadata for catalog refresh timestamps."""

    __tablename__ = "catalog_meta"

    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class AsyncTaskRecord(Base):
    """Persistent state for background sync tasks with SSE streaming & polling fallback."""

    __tablename__ = "async_tasks"

    task_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    task_type: Mapped[str] = mapped_column(String(24), nullable=False, index=True)  # MARKET | FINANCIALS
    theme_slug: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default="PENDING", nullable=False, index=True)
    total_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    success_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_items_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    current_item: Mapped[str | None] = mapped_column(String(120), nullable=True)
    provider_used: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class EntityIntelCache(Base):
    """Per-stock TTL cache for free external research intel (reports, news, disclosures)."""

    __tablename__ = "entity_intel_cache"
    __table_args__ = (UniqueConstraint("stock_code", "intel_type", name="uq_entity_intel_type"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    stock_code: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    intel_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    payload_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    data_source: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    is_partial: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class InvestmentThesis(Base):
    """Per-theme-entity investment thesis with fixed-horizon 1M/3M/6M post-hoc review (zero lookahead)."""

    __tablename__ = "investment_theses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    theme_id: Mapped[int] = mapped_column(Integer, ForeignKey("themes.id", ondelete="CASCADE"), nullable=False, index=True)
    entity_id: Mapped[int] = mapped_column(Integer, ForeignKey("entities.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    core_thesis: Mapped[str] = mapped_column(Text, default="", nullable=False)
    invalidation_criteria: Mapped[str] = mapped_column(Text, default="", nullable=False)
    opened_date: Mapped[str] = mapped_column(String(20), nullable=False)  # YYYY-MM-DD
    entry_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    benchmark_code: Mapped[str] = mapped_column(String(16), default="000300", nullable=False)
    benchmark_entry_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)  # ACTIVE | CLOSED | INVALIDATED
    reviews_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    closing_note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)
