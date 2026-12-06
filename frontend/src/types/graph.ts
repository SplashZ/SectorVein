export type EntityType = 'CORE_ANCHOR' | 'A_SHARE' | 'UNLISTED';
export type RelationTier = 'CORE' | 'DIRECT' | 'INDIRECT' | 'EQUITY';
export type StatusTier = 'CORE_LEADER' | 'KEY_PLAYER' | 'ELASTIC';
export type Credibility = 'CONFIRMED' | 'HIGH' | 'UNVERIFIED';
export type RelationType = 'DIRECT_SUPPLY' | 'INDIRECT_SUPPLY' | 'EQUITY' | 'ECOSYSTEM';
export type QuickFilter = 'ALL' | 'CORE_ONLY' | 'DIRECT_ONLY' | 'A_SHARE_ONLY';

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
  core_leaders: string[];
  last_market_sync_at: string | null;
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
  pos_x: number | null;
  pos_y: number | null;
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
