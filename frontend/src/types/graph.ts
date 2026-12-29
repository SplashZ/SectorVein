export type EntityType = 'CORE_ANCHOR' | 'A_SHARE' | 'UNLISTED';
export type RelationTier = 'CORE' | 'DIRECT' | 'INDIRECT' | 'EQUITY';
export type StatusTier = 'CORE_LEADER' | 'KEY_PLAYER' | 'ELASTIC';
export type Credibility = 'CONFIRMED' | 'HIGH' | 'UNVERIFIED';
export type RelationType = 'DIRECT_SUPPLY' | 'INDIRECT_SUPPLY' | 'EQUITY' | 'ECOSYSTEM';
export type QuickFilter = 'ALL' | 'CORE_ONLY' | 'DIRECT_ONLY' | 'A_SHARE_ONLY';
export type HeatmapMode = 'STANDARD' | 'PCT_CHG' | 'PE_VALUATION' | 'FUND_FLOW' | 'PURITY';
export type NodeHealthStatus = 'HEALTHY' | 'WATCH' | 'STALE' | 'VERIFIED_KEEP';
export type NodeOriginSource = 'SEED' | 'AUTO_JYS' | 'AUTO_EM' | 'MANUAL' | string;
export type FinancialsRefreshMode = 'MISSING_ONLY' | 'ALL' | 'SKIP';

export interface FullChainRefreshOptions {
  includeMarket: boolean;
  financialsMode: FinancialsRefreshMode;
}

export interface ThemeSummary {
  id: number;
  slug: string;
  name: string;
  description: string;
  core_entity_id: number | null;
  catalyst_summary: string;
  source_type: 'CURATED' | 'AUTO' | string;
  external_code: string | null;
  entity_count: number;
  a_share_count: number;
  segment_count: number;
  stale_count?: number;
  missing_financials_count?: number;
  core_leaders: string[];
  last_market_sync_at: string | null;
  last_financial_sync_at?: string | null;
  topology_updated_at?: string | null;
  last_topology_check_at?: string | null;
  updated_at: string | null;
}

export interface ThemeLayer {
  id: number;
  code: string;
  name: string;
  sort_order: number;
}

export interface MarketSnapshot {
  trade_date: string;
  close_price: number | null;
  pct_chg: number | null;
  total_mv: number | null;
  pe_ttm: number | null;
  pb: number | null;
  turnover_rate?: number | null;
  amount?: number | null;
  circ_mv?: number | null;
  main_net_inflow?: number | null;
  provider_timestamp?: string | null;
  is_stale?: boolean;
  fallback_from?: string | null;
  data_source: string;
  updated_at: string | null;
}

export interface GraphNodeData {
  entity_id: number;
  theme_entity_id: number;
  entity_type: EntityType;
  stock_code: string | null;
  name: string;
  industry: string | null;
  layer_code: string;
  sub_segment: string;
  relation_tier: RelationTier;
  status_tier: StatusTier;
  segment_rank: number;
  segment_total: number;
  layer_total: number;
  credibility: Credibility;
  moat_tags: string[];
  primary_product: string | null;
  products_count: number;
  evidences_count: number;
  jys_exaggerated_count: number;
  origin_source?: NodeOriginSource;
  health_status?: NodeHealthStatus;
  health_reasons?: string[];
  pos_x: number | null;
  pos_y: number | null;
  risk_badge?: 'NONE' | 'PRE_ST_HIGH' | 'LOCKUP_SOON';
  risk_badge_tip?: string | null;
  pe_percentile_in_segment?: number | null;
  purity_score?: number;
  main_net_inflow_latest?: number | null;
  market: MarketSnapshot | null;
}

export interface GraphEdgeData {
  id: number;
  source_entity_id: number;
  target_entity_id: number;
  relation_type: RelationType;
  edge_label: string;
  strength: 'CORE' | 'NORMAL';
}

export interface ThemeGraph {
  theme: ThemeSummary;
  layers: ThemeLayer[];
  nodes: GraphNodeData[];
  edges: GraphEdgeData[];
}

export interface SuppliedProduct {
  id: number;
  product_name: string;
  target_customer: string;
  market_share: string;
  description: string;
}

export interface ResearchEvidence {
  id: number;
  source_type: string;
  title: string;
  url: string | null;
  excerpt: string;
  published_date: string | null;
  freshness?: 'FRESH' | 'AGING' | 'STALE' | 'UNDATED';
  age_days?: number | null;
}

export interface NeighborEntity {
  relation_id: number;
  entity_id: number;
  name: string;
  stock_code: string | null;
  entity_type: EntityType;
  relation_type: RelationType;
  edge_label: string;
  direction: 'UPSTREAM' | 'DOWNSTREAM';
}

export interface FinancialReport {
  id: number;
  report_period: string;
  period_type: 'QUARTER' | 'ANNUAL';
  revenue: number | null;
  revenue_yoy: number | null;
  net_profit: number | null;
  net_profit_yoy: number | null;
  gross_margin: number | null;
  net_margin: number | null;
  rd_ratio: number | null;
  roe: number | null;
  manual_override: boolean;
  data_source: string;
  updated_at: string | null;
}

export interface EntityDetail {
  entity_id: number;
  theme_entity_id: number;
  entity_type: EntityType;
  stock_code: string | null;
  name: string;
  industry: string | null;
  layer_code: string;
  layer_name: string;
  sub_segment: string;
  relation_tier: RelationTier;
  status_tier: StatusTier;
  segment_rank: number;
  segment_total: number;
  layer_total: number;
  credibility: Credibility;
  moat_tags: string[];
  tech_barrier_md: string;
  revenue_exposure: string;
  jys_logic: string | null;
  jys_exaggerated_count: number;
  origin_source?: NodeOriginSource;
  health_status?: NodeHealthStatus;
  health_reasons?: string[];
  manual_fields?: string[];
  updated_at: string | null;
  market: MarketSnapshot | null;
  products: SuppliedProduct[];
  evidences: ResearchEvidence[];
  neighbors: NeighborEntity[];
  financials_quarterly: FinancialReport[];
  financials_annual: FinancialReport[];
}

export interface SyncLog {
  sync_type: string;
  status: string;
  total_count: number;
  success_count: number;
  failed_items: string[];
  provider_used: string;
  started_at: string | null;
  finished_at: string | null;
  message: string;
}

export interface SyncStatus {
  market: SyncLog | null;
  financials: SyncLog | null;
}

export interface StockLookupResult {
  stock_code: string;
  name: string | null;
  industry: string | null;
  already_in_db: boolean;
  existing_entity_id: number | null;
  market: MarketSnapshot | null;
}

export interface SuppliedProductInput {
  product_name: string;
  target_customer: string;
  market_share: string;
  description: string;
}

export interface ResearchEvidenceInput {
  source_type: string;
  title: string;
  url?: string | null;
  excerpt: string;
  published_date?: string | null;
}

export interface EntityCreatePayload {
  entity_type: 'A_SHARE' | 'UNLISTED';
  stock_code?: string | null;
  name?: string | null;
  industry?: string | null;
  layer_code: 'upstream' | 'midstream' | 'downstream';
  sub_segment: string;
  relation_tier: 'DIRECT' | 'INDIRECT' | 'EQUITY';
  status_tier: StatusTier;
  credibility: Credibility;
  moat_tags: string[];
  tech_barrier_md: string;
  revenue_exposure: string;
  products: SuppliedProductInput[];
  evidences: ResearchEvidenceInput[];
  initial_relation_type?: RelationType | null;
  initial_edge_label?: string | null;
  initial_target_entity_id?: number | null;
  auto_sync_market?: boolean;
}

export interface EntityUpdatePayload {
  name?: string;
  industry?: string | null;
  layer_code?: 'upstream' | 'midstream' | 'downstream';
  sub_segment?: string;
  relation_tier?: RelationTier;
  status_tier?: StatusTier;
  credibility?: Credibility;
  moat_tags?: string[];
  tech_barrier_md?: string;
  revenue_exposure?: string;
  products?: SuppliedProductInput[];
  evidences?: ResearchEvidenceInput[];
  manual_fields?: string[];
}

export interface RelationCreatePayload {
  source_entity_id: number;
  target_entity_id: number;
  relation_type: RelationType;
  edge_label: string;
  strength: 'CORE' | 'NORMAL';
}

export interface FinancialOverridePayload {
  report_period: string;
  period_type: 'QUARTER' | 'ANNUAL';
  revenue?: number | null;
  revenue_yoy?: number | null;
  net_profit?: number | null;
  net_profit_yoy?: number | null;
  gross_margin?: number | null;
  net_margin?: number | null;
  rd_ratio?: number | null;
  roe?: number | null;
  manual_override: boolean;
}

export interface CatalogSector {
  id: number;
  name: string;
  category: 'INDUSTRY' | 'CONCEPT' | 'HOT' | 'FORWARD' | 'DISCOVERED' | string;
  is_hot: boolean;
  hot_rank: number | null;
  has_direct_code: boolean;
  stock_count: number | null;
  status: 'AVAILABLE' | 'UNSUPPORTED' | string;
  existing_theme_slug: string | null;
}

export interface CatalogListResponse {
  items: CatalogSector[];
  hot_items: CatalogSector[];
  total_count: number;
  last_refreshed_at: string | null;
  is_refreshing: boolean;
}

export interface CatalogRefreshResponse {
  status: string;
  total_count: number;
  hot_count: number;
  message: string;
  last_refreshed_at: string | null;
}

export interface PreflightCandidate {
  code: string;
  name: string;
  stock_count: number | null;
  existing_theme_slug: string | null;
  is_large: boolean;
  recommended_limit: number | null;
}

export interface PreflightResponse {
  decision: 'EXISTING' | 'CANDIDATES' | 'REJECTED' | 'RATE_LIMITED' | 'NEED_REMOTE';
  normalized_query: string;
  reason: string;
  existing_theme: ThemeSummary | null;
  candidates: PreflightCandidate[];
  from_cache: boolean;
}

export interface ThemeGeneratePayload {
  code: string;
  name: string;
  max_stocks?: number | null;
  sync_market?: boolean;
}

export interface ThemeGenerateResponse {
  theme: ThemeSummary;
  imported_count: number;
  filtered_fake_count: number;
  skipped_non_a_share_count: number;
  market_sync_status: string;
  market_sync_message: string;
}

export interface ThemeDeleteResponse {
  deleted_slug: string;
  removed_orphan_anchors: number;
  message: string;
}

export interface AsyncSyncTask {
  task_id: string;
  task_type: 'MARKET' | 'FINANCIALS' | 'FULL_SYNC' | string;
  theme_slug: string | null;
  status: 'PENDING' | 'RUNNING' | 'SUCCESS' | 'PARTIAL' | 'FAILED' | string;
  total_count: number;
  completed_count: number;
  success_count: number;
  failed_items: string[];
  current_item: string | null;
  provider_used: string;
  message: string;
  created_at: string | null;
  started_at: string | null;
  finished_at: string | null;
  updated_at: string | null;
}

export interface ProviderCircuitState {
  host_key: string;
  state: 'CLOSED' | 'OPEN' | 'HALF_OPEN' | string;
  consecutive_failures: number;
  retry_after_seconds: number;
  total_success: number;
  total_failure: number;
  last_error: string | null;
}

export interface ProviderRunRecord {
  host_key: string;
  operation: string;
  success: boolean;
  latency_ms: number;
  error_type: string | null;
  error_message: string | null;
  timestamp: string;
}

export interface DiagnosticCheck {
  name: string;
  status: 'OK' | 'WARN' | 'ERROR';
  detail: string;
}

export interface SystemDiagnostics {
  version: string;
  overall_status: 'OK' | 'WARN' | 'ERROR';
  checks: DiagnosticCheck[];
  circuit_breakers: ProviderCircuitState[];
  recent_provider_runs: ProviderRunRecord[];
  active_tasks: AsyncSyncTask[];
}

export interface IntelModule<T = Record<string, unknown>> {
  status: 'OK' | 'PARTIAL' | 'STALE_CACHE' | 'UNAVAILABLE' | 'NOT_APPLICABLE';
  source: string;
  from_cache: boolean;
  is_stale: boolean;
  fetched_at: string | null;
  warning: string | null;
  data: T;
}

export interface BrokerReportItem {
  title: string;
  brokerage: string;
  analyst: string | null;
  publish_date: string | null;
  rating: string | null;
  eps_this_year: number | null;
  eps_next_year: number | null;
  pe_this_year: number | null;
  pe_next_year: number | null;
  url: string | null;
}

export interface ConsensusEpsItem {
  fiscal_year: string;
  consensus_eps: number | null;
}

export interface ReportsIntelData {
  reports?: BrokerReportItem[];
  consensus_eps?: ConsensusEpsItem[];
}

export interface StockNewsItem {
  title: string;
  url: string | null;
  source: string;
  published_date: string | null;
  published_at: string | null;
  snippet: string;
}

export interface NewsIntelData {
  items?: StockNewsItem[];
}

export interface LockupRecord {
  free_date: string;
  share_type: string;
  free_shares_wan: number | null;
  lift_market_cap_yi: number | null;
  total_ratio_pct: number | null;
}

export interface ShareholderPeriod {
  end_date: string | null;
  holder_count: number | null;
  change_pct: number | null;
  avg_hold_amount_wan: number | null;
}

export interface FundFlowRow {
  date: string;
  main_yi: number | null;
  super_large_yi: number | null;
  large_yi: number | null;
}

export interface EarningsForecastItem {
  kind: string;
  report_date: string | null;
  notice_date: string | null;
  predict_type: string | null;
  change_lower_pct: number | null;
  change_upper_pct: number | null;
  summary: string;
}

export interface EarningsExpressItem {
  kind: string;
  report_date: string | null;
  notice_date: string | null;
  revenue_yi: number | null;
  revenue_yoy_pct: number | null;
  net_profit_yi: number | null;
  net_profit_yoy_pct: number | null;
}

export interface DividendPlanItem {
  report_date: string | null;
  plan_text: string;
  ex_dividend_date: string | null;
  progress: string | null;
}

export interface DisclosuresIntelData {
  lockups?: {
    records: LockupRecord[];
    upcoming_90d: LockupRecord[];
    has_large_upcoming_30d: boolean;
  } | null;
  shareholders?: {
    periods: ShareholderPeriod[];
  } | null;
  fund_flow?: {
    rows: FundFlowRow[];
    latest_main_yi: number | null;
    sum_5d_main_yi: number | null;
    sum_10d_main_yi: number | null;
  } | null;
  earnings_preview?: {
    forecasts: EarningsForecastItem[];
    express: EarningsExpressItem[];
  } | null;
  dividends?: {
    plans: DividendPlanItem[];
  } | null;
  sub_errors?: Record<string, string>;
}

export interface PreStCheckItem {
  rule: string;
  level: 'HIGH' | 'MEDIUM' | 'LOW' | 'UNKNOWN' | 'INFO' | string;
  detail: string;
}

export interface PreStIntelData {
  risk_level?: 'HIGH' | 'MEDIUM' | 'LOW' | 'INSUFFICIENT_DATA' | 'NOT_APPLICABLE' | string;
  board?: string;
  confidence?: string;
  already_st?: boolean;
  basis_period?: string | null;
  checks?: PreStCheckItem[];
  missing_notes?: string[];
}

export interface EntityIntelResponse {
  entity_id: number;
  stock_code: string;
  name: string;
  reports: IntelModule<ReportsIntelData> | null;
  news: IntelModule<NewsIntelData> | null;
  disclosures: IntelModule<DisclosuresIntelData> | null;
  pre_st: IntelModule<PreStIntelData> | null;
}

export interface AdoptEvidencePayload {
  source_type: 'REPORT' | 'ANNOUNCEMENT' | 'HUDONGYI' | 'OFFICIAL_PARTNER' | 'JYS_CHAIN' | 'INTERVIEW';
  title: string;
  url?: string | null;
  excerpt: string;
  published_date?: string | null;
}

export interface AdoptEvidenceResponse {
  adopted: boolean;
  duplicate: boolean;
  evidence: ResearchEvidence;
  message: string;
}

export interface ImportCapabilities {
  vision_configured: boolean;
  max_file_mb: number;
  max_image_mb: number;
  max_rows: number;
}

export interface BulkImportCandidateOption {
  stock_code: string;
  name: string;
}

export interface BulkImportPreviewItem {
  row_index: number;
  raw_code: string | null;
  raw_name: string | null;
  stock_code: string | null;
  resolved_name: string | null;
  industry: string | null;
  sub_segment: string | null;
  logic: string | null;
  status: 'READY' | 'ALREADY_IN_THEME' | 'AMBIGUOUS' | 'UNRESOLVED';
  candidates: BulkImportCandidateOption[];
  note: string;
  confidence: 'high' | 'medium' | 'low';
  market: MarketSnapshot | null;
}

export interface BulkImportPreviewResponse {
  source_kind: 'text' | 'file' | 'image';
  vision_configured: boolean;
  total_rows: number;
  ready_count: number;
  already_count: number;
  ambiguous_count: number;
  unresolved_count: number;
  items: BulkImportPreviewItem[];
  message: string;
}

export interface BulkImportCommitItemPayload {
  stock_code: string;
  name?: string | null;
  industry?: string | null;
  layer_code: 'upstream' | 'midstream' | 'downstream';
  sub_segment: string;
  relation_tier: 'DIRECT' | 'INDIRECT' | 'EQUITY';
  status_tier: StatusTier;
  credibility: Credibility;
  logic: string;
}

export interface BulkImportCommitPayload {
  items: BulkImportCommitItemPayload[];
  auto_connect_anchor: boolean;
  auto_sync_market: boolean;
}

export interface BulkImportCommitResponse {
  committed_count: number;
  skipped_duplicate_count: number;
  failed_items: string[];
  created_entity_ids: number[];
  message: string;
}

export interface CrossThemeMembership {
  theme_slug: string;
  theme_name: string;
  source_type: string;
  layer_code: string;
  sub_segment: string;
  status_tier: string;
  relation_tier: string;
}

export interface ExternalBoardItem {
  board_code: string;
  board_name: string;
  change_pct: number | null;
  existing_theme_slug: string | null;
}

export interface EntityCrossThemesResponse {
  entity_id: number;
  stock_code: string | null;
  name: string;
  local_themes: CrossThemeMembership[];
  external_boards: ExternalBoardItem[];
  external_status: 'SKIPPED' | 'OK' | 'STALE_CACHE' | 'UNAVAILABLE' | 'NOT_APPLICABLE';
  external_from_cache: boolean;
  external_warning: string | null;
}

export interface CompsMetricSummary {
  metric: string;
  label: string;
  unit: string;
  valid_count: number;
  min: number | null;
  p25: number | null;
  median: number | null;
  p75: number | null;
  max: number | null;
  mean: number | null;
}

export interface CompsExcludedPeer {
  entity_id: number;
  stock_code: string | null;
  name: string;
  metric: string;
  metric_label: string;
  raw_value: number | null;
  reason: string;
}

export interface CompsPeerRow {
  entity_id: number;
  stock_code: string | null;
  name: string;
  industry: string | null;
  layer_code: string;
  sub_segment: string;
  status_tier: string;
  relation_tier: string;
  credibility: string;
  purity_score: number;
  close_price: number | null;
  pct_chg: number | null;
  total_mv: number | null;
  pe_ttm: number | null;
  pb: number | null;
  turnover_rate: number | null;
  revenue_yoy: number | null;
  net_profit_yoy: number | null;
  gross_margin: number | null;
  roe: number | null;
  rd_ratio: number | null;
  report_period: string | null;
  pe_vs_median_pct: number | null;
  pe_percentile: number | null;
  pb_vs_median_pct: number | null;
}

export interface ThemeCompsResponse {
  theme_slug: string;
  theme_name: string;
  slice_label: string;
  sub_segment: string | null;
  layer_code: string | null;
  available_segments: string[];
  peer_count: number;
  metrics_summary: CompsMetricSummary[];
  peers: CompsPeerRow[];
  excluded_peers: CompsExcludedPeer[];
  low_sample_warnings: string[];
  omitted_metrics: string[];
  generated_at: string;
}

export interface ThesisHorizonReview {
  horizon: '1M' | '3M' | '6M';
  target_date: string;
  review_date: string | null;
  status: 'PENDING' | 'COMPLETED' | 'UNAVAILABLE';
  stock_close: number | null;
  stock_return_pct: number | null;
  benchmark_close: number | null;
  benchmark_return_pct: number | null;
  excess_return_pct: number | null;
  note: string;
}

export interface ThesisCreatePayload {
  title: string;
  core_thesis: string;
  invalidation_criteria?: string;
  opened_date?: string;
  entry_price?: number;
  benchmark_code?: string;
}

export interface ThesisUpdatePayload {
  status?: 'ACTIVE' | 'CLOSED' | 'INVALIDATED';
  invalidation_criteria?: string;
  closing_note?: string;
}

export interface ThesisItem {
  id: number;
  theme_id: number;
  entity_id: number;
  stock_code: string | null;
  entity_name: string;
  title: string;
  core_thesis: string;
  invalidation_criteria: string;
  opened_date: string;
  entry_price: number | null;
  benchmark_code: string;
  benchmark_entry_price: number | null;
  status: 'ACTIVE' | 'CLOSED' | 'INVALIDATED';
  reviews: ThesisHorizonReview[];
  closing_note: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface AiCapabilities {
  llm_configured: boolean;
  model_name: string;
  pdf_supported: boolean;
  mcp_sdk_installed: boolean;
  audit_tolerance_pct: number;
}

export interface AuditFinding {
  level: 'PASS' | 'WARN' | 'FAIL';
  category: 'NUMERIC' | 'CONSISTENCY' | 'PLACEHOLDER' | 'MARKET_SHARE';
  metric: string;
  claimed_value: string | null;
  db_value: string | null;
  diff_pct: number | null;
  message: string;
}

export interface ReportAuditResult {
  status: 'PASS' | 'WARN' | 'FAIL';
  tolerance_pct: number;
  checked_claims_count: number;
  passed_count: number;
  warn_count: number;
  fail_count: number;
  findings: AuditFinding[];
  summary: string;
}

export interface AiExtractedDraft {
  tech_barrier_md: string | null;
  revenue_exposure: string | null;
  moat_tags: string[];
  products: SuppliedProductInput[];
  evidences: ResearchEvidenceInput[];
}

export interface AiExtractResponse {
  configured: boolean;
  draft: AiExtractedDraft | null;
  audit: ReportAuditResult;
  locked_fields: string[];
  blocked_by_lock_fields: string[];
  message: string;
}

export interface AiApplyDraftResponse {
  applied_fields: string[];
  skipped_locked_fields: string[];
  audit: ReportAuditResult;
  message: string;
}

export interface TopologyAddedItem {
  stock_code: string;
  name: string;
  industry: string | null;
  layer_code: 'upstream' | 'midstream' | 'downstream';
  sub_segment: string;
  relation_tier: 'DIRECT' | 'INDIRECT' | 'EQUITY';
  status_tier: StatusTier;
  credibility: Credibility;
  relation_type: RelationType;
  logic_summary: string;
  evidence_source_type: string;
  evidence_date: string | null;
  exaggerated_count: number;
  total_mv: number | null;
  pct_chg: number | null;
  turnover_yi: number | null;
  default_checked: boolean;
}

export interface TopologyUpdatedItem {
  entity_id: number;
  stock_code: string | null;
  name: string;
  sub_segment: string;
  origin_source: string;
  new_evidence_title: string | null;
  new_evidence_excerpt: string | null;
  new_evidence_date: string | null;
  new_evidence_source_type: string | null;
  updated_fields: string[];
  skipped_locked_fields: string[];
  change_summary: string;
}

export interface TopologyStaleSignal {
  code: string;
  label: string;
  weight: number;
  severity: 'HIGH' | 'MEDIUM' | 'LOW';
}

export type StaleResolutionAction = 'KEEP' | 'DEMOTE' | 'REMOVE' | 'VERIFY_KEEP';

export interface TopologyStaleItem {
  entity_id: number;
  stock_code: string | null;
  name: string;
  layer_code: string;
  sub_segment: string;
  status_tier: StatusTier;
  credibility: Credibility;
  origin_source: string;
  staleness_score: number;
  signals: TopologyStaleSignal[];
  is_protected: boolean;
  protection_reasons: string[];
  recommended_action: StaleResolutionAction;
}

export interface TopologyRefreshPreviewResponse {
  preview_id: string;
  decision: 'UP_TO_DATE' | 'HAS_DIFF' | 'SANITY_GUARD_ABORTED';
  theme_slug: string;
  upstream_count: number;
  existing_a_share_count: number;
  unchanged_count: number;
  sanity_warning: string | null;
  added_candidates: TopologyAddedItem[];
  updated_items: TopologyUpdatedItem[];
  stale_items: TopologyStaleItem[];
  checked_at: string;
  message: string;
}

export interface TopologyAddedCommitItem {
  stock_code: string;
  layer_code?: 'upstream' | 'midstream' | 'downstream';
  sub_segment?: string;
  status_tier?: StatusTier;
}

export interface TopologyStaleActionInput {
  entity_id: number;
  action: StaleResolutionAction;
}

export interface TopologyRefreshCommitPayload {
  preview_id: string;
  accept_added: TopologyAddedCommitItem[];
  accept_updated_entity_ids: number[];
  stale_actions: TopologyStaleActionInput[];
}

export interface TopologyRefreshCommitResponse {
  theme_slug: string;
  added_count: number;
  updated_count: number;
  demoted_count: number;
  removed_count: number;
  verified_keep_count: number;
  healed_edges_count: number;
  persisted_quotes_count: number;
  topology_updated_at: string;
  message: string;
}

export interface EntityHealthPatchResponse {
  entity_id: number;
  health_status: NodeHealthStatus;
  health_reasons: string[];
  topology_updated_at: string | null;
  message: string;
}
