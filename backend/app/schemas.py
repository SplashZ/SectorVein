"""Pydantic v2 API schemas matching docs/SPEC.md contracts."""

from __future__ import annotations

from datetime import datetime
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

_QUARTER_PERIOD_RE = re.compile(r"^\d{4}Q[1-4]$")
_ANNUAL_PERIOD_RE = re.compile(r"^\d{4}FY$")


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
    source_type: str = "CURATED"
    external_code: str | None = None
    entity_count: int
    a_share_count: int
    segment_count: int = 0
    core_leaders: list[str] = Field(default_factory=list)
    last_market_sync_at: datetime | None = None
    updated_at: datetime | None = None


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
    relation_id: int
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


# ── M3 Write & Maintenance Contracts ────────────────────────────────────────


class SuppliedProductIn(BaseModel):
    product_name: str = Field(..., min_length=1, max_length=160)
    target_customer: str = Field(default="", max_length=160)
    market_share: str = Field(default="", max_length=160)
    description: str = Field(default="")


class ResearchEvidenceIn(BaseModel):
    source_type: Literal[
        "OFFICIAL_PARTNER",
        "ANNOUNCEMENT",
        "HUDONGYI",
        "REPORT",
        "JYS_CHAIN",
        "INTERVIEW",
    ] = "ANNOUNCEMENT"
    title: str = Field(..., min_length=1, max_length=240)
    url: str | None = Field(default=None, max_length=500)
    excerpt: str = Field(default="")
    published_date: str | None = Field(default=None, max_length=20)


class EntityCreateIn(BaseModel):
    entity_type: Literal["A_SHARE", "UNLISTED"] = "A_SHARE"
    stock_code: str | None = Field(default=None, max_length=16)
    name: str | None = Field(default=None, max_length=120)
    industry: str | None = Field(default=None, max_length=120)
    layer_code: Literal["upstream", "midstream", "downstream"] = "upstream"
    sub_segment: str = Field(..., min_length=1, max_length=80)
    relation_tier: Literal["DIRECT", "INDIRECT", "EQUITY"] = "DIRECT"
    status_tier: Literal["CORE_LEADER", "KEY_PLAYER", "ELASTIC"] = "KEY_PLAYER"
    credibility: Literal["CONFIRMED", "HIGH", "UNVERIFIED"] = "HIGH"
    moat_tags: list[str] = Field(default_factory=list)
    tech_barrier_md: str = Field(default="")
    revenue_exposure: str = Field(default="")
    products: list[SuppliedProductIn] = Field(default_factory=list)
    evidences: list[ResearchEvidenceIn] = Field(default_factory=list)
    initial_relation_type: Literal["DIRECT_SUPPLY", "INDIRECT_SUPPLY", "EQUITY", "ECOSYSTEM"] | None = None
    initial_edge_label: str | None = Field(default=None, max_length=120)
    initial_target_entity_id: int | None = None
    auto_sync_market: bool = True


class EntityUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    industry: str | None = Field(default=None, max_length=120)
    layer_code: Literal["upstream", "midstream", "downstream"] | None = None
    sub_segment: str | None = Field(default=None, min_length=1, max_length=80)
    relation_tier: Literal["CORE", "DIRECT", "INDIRECT", "EQUITY"] | None = None
    status_tier: Literal["CORE_LEADER", "KEY_PLAYER", "ELASTIC"] | None = None
    credibility: Literal["CONFIRMED", "HIGH", "UNVERIFIED"] | None = None
    moat_tags: list[str] | None = None
    tech_barrier_md: str | None = None
    revenue_exposure: str | None = None
    products: list[SuppliedProductIn] | None = None
    evidences: list[ResearchEvidenceIn] | None = None


class RelationCreateIn(BaseModel):
    source_entity_id: int
    target_entity_id: int
    relation_type: Literal["DIRECT_SUPPLY", "INDIRECT_SUPPLY", "EQUITY", "ECOSYSTEM"] = "DIRECT_SUPPLY"
    edge_label: str = Field(default="", max_length=120)
    strength: Literal["CORE", "NORMAL"] = "NORMAL"


class FinancialOverrideIn(BaseModel):
    report_period: str = Field(..., min_length=4, max_length=20)
    period_type: Literal["QUARTER", "ANNUAL"]
    revenue: float | None = None
    revenue_yoy: float | None = None
    net_profit: float | None = None
    net_profit_yoy: float | None = None
    gross_margin: float | None = None
    net_margin: float | None = None
    rd_ratio: float | None = None
    roe: float | None = None
    manual_override: bool = True

    @model_validator(mode="after")
    def _validate_period_format(self) -> FinancialOverrideIn:
        normalized = self.report_period.strip().upper()
        if self.period_type == "QUARTER" and not _QUARTER_PERIOD_RE.match(normalized):
            raise ValueError("季度报告期格式必须为 YYYYQ1~YYYYQ4（例如 2026Q3）")
        if self.period_type == "ANNUAL" and not _ANNUAL_PERIOD_RE.match(normalized):
            raise ValueError("年度报告期格式必须为 YYYYFY（例如 2025FY）")
        self.report_period = normalized
        return self


class StockLookupOut(_Schema):
    stock_code: str
    name: str | None = None
    industry: str | None = None
    already_in_db: bool = False
    existing_entity_id: int | None = None
    market: MarketSnapshotOut | None = None


class JysImportRequest(BaseModel):
    mode: Literal["preview", "commit"] = "preview"
    json_path: str | None = None
    keyword: str | None = None
    raw_payload: dict[str, Any] | None = None
    exclude_fake: bool = True
    skip_non_a_share: bool = False


class JysCandidateOut(_Schema):
    entity_type: str
    stock_code: str | None = None
    name: str
    layer_code: str
    sub_segment: str
    credibility: str
    jys_logic: str
    exaggerated_count: int = 0
    fake_count: int = 0
    already_in_theme: bool = False


class JysImportOut(_Schema):
    mode: str
    total_parsed: int
    filtered_fake_count: int
    skipped_non_a_share_count: int
    downgraded_unverified_count: int
    committed_count: int = 0
    candidates: list[JysCandidateOut]
    message: str


class CatalogSectorOut(_Schema):
    id: int
    name: str
    category: str
    is_hot: bool = False
    hot_rank: int | None = None
    has_direct_code: bool = False
    stock_count: int | None = None
    status: str = "AVAILABLE"
    existing_theme_slug: str | None = None


class CatalogListOut(_Schema):
    items: list[CatalogSectorOut]
    hot_items: list[CatalogSectorOut]
    total_count: int
    last_refreshed_at: datetime | None = None
    is_refreshing: bool = False


class CatalogRefreshOut(_Schema):
    status: str
    total_count: int
    hot_count: int
    message: str
    last_refreshed_at: datetime | None = None


class PreflightRequestIn(BaseModel):
    query: str = Field(..., min_length=1, max_length=60)
    catalog_id: int | None = None
    force_remote: bool = False


class PreflightCandidateOut(_Schema):
    code: str
    name: str
    stock_count: int | None = None
    existing_theme_slug: str | None = None
    is_large: bool = False
    recommended_limit: int | None = None


class PreflightResponseOut(_Schema):
    decision: Literal["EXISTING", "CANDIDATES", "REJECTED", "RATE_LIMITED", "NEED_REMOTE"]
    normalized_query: str
    reason: str
    existing_theme: ThemeSummaryOut | None = None
    candidates: list[PreflightCandidateOut] = Field(default_factory=list)
    from_cache: bool = False


class ThemeGenerateIn(BaseModel):
    code: str = Field(..., min_length=1, max_length=40)
    name: str = Field(..., min_length=1, max_length=120)
    max_stocks: int | None = Field(default=None, ge=3, le=500)
    sync_market: bool = True


class ThemeGenerateOut(_Schema):
    theme: ThemeSummaryOut
    imported_count: int
    filtered_fake_count: int
    skipped_non_a_share_count: int
    market_sync_status: str
    market_sync_message: str


class ThemeDeleteOut(_Schema):
    deleted_slug: str
    removed_orphan_anchors: int = 0
    message: str
