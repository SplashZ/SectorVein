import type {
  CatalogListResponse,
  CatalogRefreshResponse,
  EntityCreatePayload,
  EntityDetail,
  EntityUpdatePayload,
  FinancialOverridePayload,
  FinancialReport,
  GraphEdgeData,
  PreflightResponse,
  RelationCreatePayload,
  StockLookupResult,
  SyncLog,
  SyncStatus,
  ThemeDeleteResponse,
  ThemeGeneratePayload,
  ThemeGenerateResponse,
  ThemeGraph,
  ThemeSummary,
} from '../types/graph';

const API_BASE = '/api';

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    let detail = '';
    try {
      const parsed = await res.json();
      detail = typeof parsed?.detail === 'string' ? parsed.detail : JSON.stringify(parsed);
    } catch {
      detail = await res.text().catch(() => '');
    }
    throw new Error(detail || `API ${path} failed (${res.status})`);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export function fetchThemes(): Promise<ThemeSummary[]> {
  return requestJson<ThemeSummary[]>('/themes');
}

export function fetchThemeGraph(slug: string): Promise<ThemeGraph> {
  return requestJson<ThemeGraph>(`/themes/${encodeURIComponent(slug)}/graph`);
}

export function fetchEntityDetail(slug: string, entityId: number): Promise<EntityDetail> {
  return requestJson<EntityDetail>(`/themes/${encodeURIComponent(slug)}/entities/${entityId}`);
}

export function fetchSyncStatus(): Promise<SyncStatus> {
  return requestJson<SyncStatus>('/sync/status');
}

export interface SyncTriggerPayload {
  theme_slug?: string;
  stock_codes?: string[];
}

export function triggerMarketSync(payload: SyncTriggerPayload = {}): Promise<SyncLog> {
  return requestJson<SyncLog>('/sync/market', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function triggerFinancialsSync(payload: SyncTriggerPayload = {}): Promise<SyncLog> {
  return requestJson<SyncLog>('/sync/financials', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function lookupStock(stockCode: string): Promise<StockLookupResult> {
  return requestJson<StockLookupResult>(`/stocks/lookup/${encodeURIComponent(stockCode.trim())}`);
}

export function createThemeEntity(slug: string, payload: EntityCreatePayload): Promise<EntityDetail> {
  return requestJson<EntityDetail>(`/themes/${encodeURIComponent(slug)}/entities`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateThemeEntity(
  slug: string,
  entityId: number,
  payload: EntityUpdatePayload,
): Promise<EntityDetail> {
  return requestJson<EntityDetail>(`/themes/${encodeURIComponent(slug)}/entities/${entityId}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function deleteThemeEntity(slug: string, entityId: number): Promise<void> {
  return requestJson<void>(`/themes/${encodeURIComponent(slug)}/entities/${entityId}`, {
    method: 'DELETE',
  });
}

export function createThemeRelation(
  slug: string,
  payload: RelationCreatePayload,
): Promise<GraphEdgeData> {
  return requestJson<GraphEdgeData>(`/themes/${encodeURIComponent(slug)}/relations`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function deleteThemeRelation(slug: string, relationId: number): Promise<void> {
  return requestJson<void>(`/themes/${encodeURIComponent(slug)}/relations/${relationId}`, {
    method: 'DELETE',
  });
}

export function upsertManualFinancial(
  entityId: number,
  payload: FinancialOverridePayload,
): Promise<FinancialReport> {
  return requestJson<FinancialReport>(`/entities/${entityId}/financials`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function fetchCatalogSectors(q?: string, limit = 600): Promise<CatalogListResponse> {
  const params = new URLSearchParams();
  if (q && q.trim()) params.set('q', q.trim());
  params.set('limit', String(limit));
  return requestJson<CatalogListResponse>(`/catalog/sectors?${params.toString()}`);
}

export function refreshCatalogSectors(): Promise<CatalogRefreshResponse> {
  return requestJson<CatalogRefreshResponse>('/catalog/refresh', {
    method: 'POST',
  });
}

export function preflightTheme(payload: {
  query: string;
  catalog_id?: number | null;
  force_remote?: boolean;
}): Promise<PreflightResponse> {
  return requestJson<PreflightResponse>('/themes/preflight', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function generateTheme(payload: ThemeGeneratePayload): Promise<ThemeGenerateResponse> {
  return requestJson<ThemeGenerateResponse>('/themes/generate', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function deleteTheme(slug: string, force = false): Promise<ThemeDeleteResponse> {
  const suffix = force ? '?force=true' : '';
  return requestJson<ThemeDeleteResponse>(`/themes/${encodeURIComponent(slug)}${suffix}`, {
    method: 'DELETE',
  });
}
