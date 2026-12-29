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
    stale_count: int = 0
    missing_financials_count: int = 0
    core_leaders: list[str] = Field(default_factory=list)
    last_market_sync_at: datetime | None = None
    last_financial_sync_at: datetime | None = None
    topology_updated_at: datetime | None = None
    last_topology_check_at: datetime | None = None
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
    turnover_rate: float | None = None
    amount: float | None = None
    circ_mv: float | None = None
    main_net_inflow: float | None = None
    provider_timestamp: str | None = None
    is_stale: bool = False
    fallback_from: str | None = None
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
    freshness: Literal["FRESH", "AGING", "STALE", "UNDATED"] = "UNDATED"
    age_days: int | None = None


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
    origin_source: str = "SEED"
    health_status: Literal["HEALTHY", "WATCH", "STALE", "VERIFIED_KEEP"] = "HEALTHY"
    health_reasons: list[str] = Field(default_factory=list)
    pos_x: float | None = None
    pos_y: float | None = None
    risk_badge: Literal["NONE", "PRE_ST_HIGH", "LOCKUP_SOON"] = "NONE"
    risk_badge_tip: str | None = None
    pe_percentile_in_segment: float | None = None
    purity_score: int = 50
    main_net_inflow_latest: float | None = None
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
    origin_source: str = "SEED"
    health_status: Literal["HEALTHY", "WATCH", "STALE", "VERIFIED_KEEP"] = "HEALTHY"
    health_reasons: list[str] = Field(default_factory=list)
    manual_fields: list[str] = Field(default_factory=list)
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
    manual_fields: list[str] | None = None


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


# ── M6 Async Tasks & Diagnostics Contracts ──────────────────────────────────


class AsyncSyncTaskIn(BaseModel):
    task_type: Literal["MARKET", "FINANCIALS", "FULL_SYNC"]
    theme_slug: str | None = None
    stock_codes: list[str] | None = None
    include_market: bool = True
    financials_mode: Literal["MISSING_ONLY", "ALL", "SKIP"] = "MISSING_ONLY"


class AsyncTaskOut(_Schema):
    task_id: str
    task_type: str
    theme_slug: str | None = None
    status: str
    total_count: int = 0
    completed_count: int = 0
    success_count: int = 0
    failed_items: list[str] = Field(default_factory=list)
    current_item: str | None = None
    provider_used: str = ""
    message: str = ""
    created_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    updated_at: datetime | None = None


class ProviderCircuitStateOut(_Schema):
    host_key: str
    state: str
    consecutive_failures: int
    retry_after_seconds: float
    total_success: int
    total_failure: int
    last_error: str | None = None


class ProviderRunOut(_Schema):
    host_key: str
    operation: str
    success: bool
    latency_ms: int
    error_type: str | None = None
    error_message: str | None = None
    timestamp: str


class DiagnosticCheckOut(_Schema):
    name: str
    status: Literal["OK", "WARN", "ERROR"]
    detail: str


class SystemDiagnosticsOut(_Schema):
    version: str
    overall_status: Literal["OK", "WARN", "ERROR"]
    checks: list[DiagnosticCheckOut]
    circuit_breakers: list[ProviderCircuitStateOut]
    recent_provider_runs: list[ProviderRunOut]
    active_tasks: list[AsyncTaskOut] = Field(default_factory=list)


# ── M7 Free Research Intel & Evidence Adoption Contracts ────────────────────


class IntelModuleOut(_Schema):
    status: Literal["OK", "PARTIAL", "STALE_CACHE", "UNAVAILABLE", "NOT_APPLICABLE"]
    source: str = ""
    from_cache: bool = False
    is_stale: bool = False
    fetched_at: datetime | None = None
    warning: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)


class EntityIntelOut(_Schema):
    entity_id: int
    stock_code: str
    name: str
    reports: IntelModuleOut | None = None
    news: IntelModuleOut | None = None
    disclosures: IntelModuleOut | None = None
    pre_st: IntelModuleOut | None = None


class AdoptEvidenceIn(BaseModel):
    source_type: Literal["REPORT", "ANNOUNCEMENT", "HUDONGYI", "OFFICIAL_PARTNER", "JYS_CHAIN", "INTERVIEW"] = "REPORT"
    title: str = Field(..., min_length=1, max_length=240)
    url: str | None = Field(default=None, max_length=500)
    excerpt: str = Field(default="")
    published_date: str | None = Field(default=None, max_length=20)


class AdoptEvidenceOut(_Schema):
    adopted: bool
    duplicate: bool = False
    evidence: ResearchEvidenceOut
    message: str


# ── M8 Bulk Smart Import & Cross-Theme Discovery Contracts ──────────────────


class ImportCapabilitiesOut(_Schema):
    vision_configured: bool = False
    max_file_mb: int = 2
    max_image_mb: int = 5
    max_rows: int = 120


class BulkImportTextPreviewIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=102400)


class BulkImportCandidateOptionOut(_Schema):
    stock_code: str
    name: str


class BulkImportPreviewItemOut(_Schema):
    row_index: int
    raw_code: str | None = None
    raw_name: str | None = None
    stock_code: str | None = None
    resolved_name: str | None = None
    industry: str | None = None
    sub_segment: str | None = None
    logic: str | None = None
    status: Literal["READY", "ALREADY_IN_THEME", "AMBIGUOUS", "UNRESOLVED"]
    candidates: list[BulkImportCandidateOptionOut] = Field(default_factory=list)
    note: str = ""
    confidence: Literal["high", "medium", "low"] = "medium"
    market: MarketSnapshotOut | None = None


class BulkImportPreviewOut(_Schema):
    source_kind: Literal["text", "file", "image"]
    vision_configured: bool = False
    total_rows: int = 0
    ready_count: int = 0
    already_count: int = 0
    ambiguous_count: int = 0
    unresolved_count: int = 0
    items: list[BulkImportPreviewItemOut] = Field(default_factory=list)
    message: str = ""


class BulkImportCommitItemIn(BaseModel):
    stock_code: str = Field(..., min_length=6, max_length=16)
    name: str | None = Field(default=None, max_length=120)
    industry: str | None = Field(default=None, max_length=120)
    layer_code: Literal["upstream", "midstream", "downstream"] = "upstream"
    sub_segment: str = Field(default="核心环节", min_length=1, max_length=80)
    relation_tier: Literal["DIRECT", "INDIRECT", "EQUITY"] = "DIRECT"
    status_tier: Literal["CORE_LEADER", "KEY_PLAYER", "ELASTIC"] = "KEY_PLAYER"
    credibility: Literal["CONFIRMED", "HIGH", "UNVERIFIED"] = "HIGH"
    logic: str = Field(default="")


class BulkImportCommitIn(BaseModel):
    items: list[BulkImportCommitItemIn] = Field(..., min_length=1, max_length=120)
    auto_connect_anchor: bool = True
    auto_sync_market: bool = True


class BulkImportCommitOut(_Schema):
    committed_count: int = 0
    skipped_duplicate_count: int = 0
    failed_items: list[str] = Field(default_factory=list)
    created_entity_ids: list[int] = Field(default_factory=list)
    message: str = ""


class CrossThemeMembershipOut(_Schema):
    theme_slug: str
    theme_name: str
    source_type: str = "CURATED"
    layer_code: str
    sub_segment: str
    status_tier: str
    relation_tier: str


class ExternalBoardItemOut(_Schema):
    board_code: str
    board_name: str
    change_pct: float | None = None
    existing_theme_slug: str | None = None


class EntityCrossThemesOut(_Schema):
    entity_id: int
    stock_code: str | None = None
    name: str
    local_themes: list[CrossThemeMembershipOut] = Field(default_factory=list)
    external_boards: list[ExternalBoardItemOut] = Field(default_factory=list)
    external_status: Literal["SKIPPED", "OK", "STALE_CACHE", "UNAVAILABLE", "NOT_APPLICABLE"] = "SKIPPED"
    external_from_cache: bool = False
    external_warning: str | None = None


# ── M9 Institutional Comps, Heatmap & Investment Thesis Review Contracts ────


class CompsMetricSummaryOut(_Schema):
    metric: str
    label: str
    unit: str
    valid_count: int = 0
    min: float | None = None
    p25: float | None = None
    median: float | None = None
    p75: float | None = None
    max: float | None = None
    mean: float | None = None


class CompsExcludedPeerOut(_Schema):
    entity_id: int
    stock_code: str | None = None
    name: str
    metric: str
    metric_label: str
    raw_value: float | None = None
    reason: str


class CompsPeerRowOut(_Schema):
    entity_id: int
    stock_code: str | None = None
    name: str
    industry: str | None = None
    layer_code: str
    sub_segment: str
    status_tier: str
    relation_tier: str
    credibility: str
    purity_score: int = 50
    close_price: float | None = None
    pct_chg: float | None = None
    total_mv: float | None = None
    pe_ttm: float | None = None
    pb: float | None = None
    turnover_rate: float | None = None
    revenue_yoy: float | None = None
    net_profit_yoy: float | None = None
    gross_margin: float | None = None
    roe: float | None = None
    rd_ratio: float | None = None
    report_period: str | None = None
    pe_vs_median_pct: float | None = None
    pe_percentile: float | None = None
    pb_vs_median_pct: float | None = None


class ThemeCompsOut(_Schema):
    theme_slug: str
    theme_name: str
    slice_label: str
    sub_segment: str | None = None
    layer_code: str | None = None
    available_segments: list[str] = Field(default_factory=list)
    peer_count: int = 0
    metrics_summary: list[CompsMetricSummaryOut] = Field(default_factory=list)
    peers: list[CompsPeerRowOut] = Field(default_factory=list)
    excluded_peers: list[CompsExcludedPeerOut] = Field(default_factory=list)
    low_sample_warnings: list[str] = Field(default_factory=list)
    omitted_metrics: list[str] = Field(default_factory=list)
    generated_at: datetime


class ThesisHorizonReviewOut(_Schema):
    horizon: Literal["1M", "3M", "6M"]
    target_date: str
    review_date: str | None = None
    status: Literal["PENDING", "COMPLETED", "UNAVAILABLE"] = "PENDING"
    stock_close: float | None = None
    stock_return_pct: float | None = None
    benchmark_close: float | None = None
    benchmark_return_pct: float | None = None
    excess_return_pct: float | None = None
    note: str = ""


class ThesisCreateIn(BaseModel):
    title: str = Field(..., min_length=2, max_length=160)
    core_thesis: str = Field(..., min_length=4)
    invalidation_criteria: str = Field(default="")
    opened_date: str | None = Field(default=None, max_length=20)
    entry_price: float | None = None
    benchmark_code: str = Field(default="000300", max_length=16)


class ThesisUpdateIn(BaseModel):
    status: Literal["ACTIVE", "CLOSED", "INVALIDATED"] | None = None
    invalidation_criteria: str | None = None
    closing_note: str | None = None


class ThesisOut(_Schema):
    id: int
    theme_id: int
    entity_id: int
    stock_code: str | None = None
    entity_name: str = ""
    title: str
    core_thesis: str
    invalidation_criteria: str
    opened_date: str
    entry_price: float | None = None
    benchmark_code: str = "000300"
    benchmark_entry_price: float | None = None
    status: Literal["ACTIVE", "CLOSED", "INVALIDATED"] = "ACTIVE"
    reviews: list[ThesisHorizonReviewOut] = Field(default_factory=list)
    closing_note: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None


# ── M10 Anti-Hallucination Report Audit & Optional AI Extraction Contracts ──


class AiCapabilitiesOut(_Schema):
    llm_configured: bool = False
    model_name: str = "gpt-4o-mini"
    pdf_supported: bool = False
    mcp_sdk_installed: bool = False
    audit_tolerance_pct: float = 1.0


class AuditFindingOut(_Schema):
    level: Literal["PASS", "WARN", "FAIL"]
    category: Literal["NUMERIC", "CONSISTENCY", "PLACEHOLDER", "MARKET_SHARE"]
    metric: str
    claimed_value: str | None = None
    db_value: str | None = None
    diff_pct: float | None = None
    message: str


class ReportAuditOut(_Schema):
    status: Literal["PASS", "WARN", "FAIL"]
    tolerance_pct: float = 1.0
    checked_claims_count: int = 0
    passed_count: int = 0
    warn_count: int = 0
    fail_count: int = 0
    findings: list[AuditFindingOut] = Field(default_factory=list)
    summary: str = ""


class ReportAuditTextIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=60000)


class AiExtractedDraftOut(_Schema):
    tech_barrier_md: str | None = None
    revenue_exposure: str | None = None
    moat_tags: list[str] = Field(default_factory=list)
    products: list[SuppliedProductIn] = Field(default_factory=list)
    evidences: list[ResearchEvidenceIn] = Field(default_factory=list)


class AiExtractIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=60000)
    source_title: str | None = Field(default=None, max_length=200)


class AiExtractOut(_Schema):
    configured: bool = False
    draft: AiExtractedDraftOut | None = None
    audit: ReportAuditOut
    locked_fields: list[str] = Field(default_factory=list)
    blocked_by_lock_fields: list[str] = Field(default_factory=list)
    message: str = ""


class AiApplyDraftIn(BaseModel):
    draft: AiExtractedDraftOut
    force_override_locked: bool = False


class AiApplyDraftOut(_Schema):
    applied_fields: list[str] = Field(default_factory=list)
    skipped_locked_fields: list[str] = Field(default_factory=list)
    audit: ReportAuditOut
    message: str = ""


# ── M11 Incremental Topology Refresh & Node Health Audit Contracts ──────────


class TopologyAddedItemOut(_Schema):
    stock_code: str
    name: str
    industry: str | None = None
    layer_code: Literal["upstream", "midstream", "downstream"]
    sub_segment: str
    relation_tier: Literal["DIRECT", "INDIRECT", "EQUITY"]
    status_tier: Literal["CORE_LEADER", "KEY_PLAYER", "ELASTIC"]
    credibility: Literal["CONFIRMED", "HIGH", "UNVERIFIED"]
    relation_type: Literal["DIRECT_SUPPLY", "INDIRECT_SUPPLY", "EQUITY", "ECOSYSTEM"]
    logic_summary: str
    evidence_source_type: str = "JYS_CHAIN"
    evidence_date: str | None = None
    exaggerated_count: int = 0
    total_mv: float | None = None
    pct_chg: float | None = None
    turnover_yi: float | None = None
    default_checked: bool = True


class TopologyUpdatedItemOut(_Schema):
    entity_id: int
    stock_code: str | None = None
    name: str
    sub_segment: str
    origin_source: str
    new_evidence_title: str | None = None
    new_evidence_excerpt: str | None = None
    new_evidence_date: str | None = None
    new_evidence_source_type: str | None = None
    updated_fields: list[str] = Field(default_factory=list)
    skipped_locked_fields: list[str] = Field(default_factory=list)
    change_summary: str


class TopologyStaleSignalOut(_Schema):
    code: str
    label: str
    weight: int
    severity: Literal["HIGH", "MEDIUM", "LOW"]


class TopologyStaleItemOut(_Schema):
    entity_id: int
    stock_code: str | None = None
    name: str
    layer_code: str
    sub_segment: str
    status_tier: str
    credibility: str
    origin_source: str
    staleness_score: int
    signals: list[TopologyStaleSignalOut] = Field(default_factory=list)
    is_protected: bool = False
    protection_reasons: list[str] = Field(default_factory=list)
    recommended_action: Literal["KEEP", "DEMOTE", "REMOVE", "VERIFY_KEEP"] = "DEMOTE"


class TopologyRefreshPreviewIn(BaseModel):
    force_compare: bool = False


class TopologyRefreshPreviewOut(_Schema):
    preview_id: str
    decision: Literal["UP_TO_DATE", "HAS_DIFF", "SANITY_GUARD_ABORTED"]
    theme_slug: str
    upstream_count: int = 0
    existing_a_share_count: int = 0
    unchanged_count: int = 0
    sanity_warning: str | None = None
    added_candidates: list[TopologyAddedItemOut] = Field(default_factory=list)
    updated_items: list[TopologyUpdatedItemOut] = Field(default_factory=list)
    stale_items: list[TopologyStaleItemOut] = Field(default_factory=list)
    checked_at: datetime
    message: str


class TopologyAddedCommitItemIn(BaseModel):
    stock_code: str = Field(..., min_length=6, max_length=16)
    layer_code: Literal["upstream", "midstream", "downstream"] | None = None
    sub_segment: str | None = Field(default=None, max_length=80)
    status_tier: Literal["CORE_LEADER", "KEY_PLAYER", "ELASTIC"] | None = None


class TopologyStaleActionIn(BaseModel):
    entity_id: int
    action: Literal["KEEP", "DEMOTE", "REMOVE", "VERIFY_KEEP"]


class TopologyRefreshCommitIn(BaseModel):
    preview_id: str = Field(..., min_length=4, max_length=80)
    accept_added: list[TopologyAddedCommitItemIn] = Field(default_factory=list)
    accept_updated_entity_ids: list[int] = Field(default_factory=list)
    stale_actions: list[TopologyStaleActionIn] = Field(default_factory=list)


class TopologyRefreshCommitOut(_Schema):
    theme_slug: str
    added_count: int = 0
    updated_count: int = 0
    demoted_count: int = 0
    removed_count: int = 0
    verified_keep_count: int = 0
    healed_edges_count: int = 0
    persisted_quotes_count: int = 0
    topology_updated_at: datetime
    message: str


class EntityHealthPatchIn(BaseModel):
    health_status: Literal["HEALTHY", "VERIFIED_KEEP"] = "VERIFIED_KEEP"


class EntityHealthPatchOut(_Schema):
    entity_id: int
    health_status: Literal["HEALTHY", "WATCH", "STALE", "VERIFIED_KEEP"]
    health_reasons: list[str] = Field(default_factory=list)
    topology_updated_at: datetime | None = None
    message: str
