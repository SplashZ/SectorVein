"""Pydantic v2 API schemas matching docs/SPEC.md contracts."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class _Schema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class HealthOut(_Schema):
    status: str
    version: str
    themes_count: int
    entities_count: int


class ThemeSummaryOut(_Schema):
    id: int
    slug: str
    name: str
    description: str
    core_entity_id: int | None
    catalyst_summary: str
    entity_count: int
    a_share_count: int


class ThemeLayerOut(_Schema):
    id: int
    code: str
    name: str
    sort_order: int


class MarketSnapshotOut(_Schema):
    trade_date: str
    close_price: float | None = None
    pct_chg: float | None = None
    total_mv: float | None = None
    pe_ttm: float | None = None
    pb: float | None = None
    data_source: str
    updated_at: datetime | None = None


class SuppliedProductOut(_Schema):
    id: int
    product_name: str
    target_customer: str
    market_share: str
    description: str


class ResearchEvidenceOut(_Schema):
    id: int
    source_type: str
    title: str
    url: str | None = None
    excerpt: str
    published_date: str | None = None


class FinancialReportOut(_Schema):
    id: int
    report_period: str
    period_type: str
    revenue: float | None = None
    revenue_yoy: float | None = None
    net_profit: float | None = None
    net_profit_yoy: float | None = None
    gross_margin: float | None = None
    net_margin: float | None = None
    rd_ratio: float | None = None
    roe: float | None = None
    manual_override: bool = False
    data_source: str
    updated_at: datetime | None = None


class GraphNodeOut(_Schema):
    entity_id: int
    theme_entity_id: int
    entity_type: str
    stock_code: str | None = None
    name: str
    industry: str | None = None
    layer_code: str
    sub_segment: str
    relation_tier: str
    status_tier: str
    segment_rank: int
    segment_total: int
    layer_total: int
    credibility: str
    moat_tags: list[str]
    primary_product: str | None = None
    products_count: int
    evidences_count: int
    jys_exaggerated_count: int = 0
    pos_x: float | None = None
    pos_y: float | None = None
    market: MarketSnapshotOut | None = None


class GraphEdgeOut(_Schema):
    id: int
    source_entity_id: int
    target_entity_id: int
    relation_type: str
    edge_label: str
    strength: str


class ThemeGraphOut(_Schema):
    theme: ThemeSummaryOut
    layers: list[ThemeLayerOut]
    nodes: list[GraphNodeOut]
    edges: list[GraphEdgeOut]


class NeighborEntityOut(_Schema):
    entity_id: int
    name: str
    stock_code: str | None = None
    entity_type: str
    relation_type: str
    edge_label: str
    direction: str  # UPSTREAM | DOWNSTREAM


class EntityDetailOut(_Schema):
    entity_id: int
    theme_entity_id: int
    entity_type: str
    stock_code: str | None = None
    name: str
    industry: str | None = None
    layer_code: str
    layer_name: str
    sub_segment: str
    relation_tier: str
    status_tier: str
    segment_rank: int
    segment_total: int
    layer_total: int
    credibility: str
    moat_tags: list[str]
    tech_barrier_md: str
    revenue_exposure: str
    jys_logic: str | None = None
    jys_exaggerated_count: int = 0
    updated_at: datetime | None = None
    market: MarketSnapshotOut | None = None
    products: list[SuppliedProductOut]
    evidences: list[ResearchEvidenceOut]
    neighbors: list[NeighborEntityOut]
    financials_quarterly: list[FinancialReportOut]
    financials_annual: list[FinancialReportOut]


class SyncTriggerRequest(BaseModel):
    theme_slug: str | None = None
    stock_codes: list[str] | None = None


class SyncLogOut(_Schema):
    sync_type: str
    status: str
    total_count: int
    success_count: int
    failed_items: list[str]
    provider_used: str
    started_at: datetime | None = None
    finished_at: datetime | None = None
    message: str


class SyncStatusOut(_Schema):
    market: SyncLogOut | None = None
    financials: SyncLogOut | None = None
