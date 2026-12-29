import type {
  AdoptEvidencePayload,
  AdoptEvidenceResponse,
  AiApplyDraftResponse,
  AiCapabilities,
  AiExtractedDraft,
  AiExtractResponse,
  AsyncSyncTask,
  BulkImportCommitPayload,
  BulkImportCommitResponse,
  BulkImportPreviewResponse,
  CatalogListResponse,
  CatalogRefreshResponse,
  EntityCreatePayload,
  EntityCrossThemesResponse,
  EntityDetail,
  EntityHealthPatchResponse,
  EntityIntelResponse,
  EntityUpdatePayload,
  FinancialOverridePayload,
  FinancialReport,
  FinancialsRefreshMode,
  GraphEdgeData,
  ImportCapabilities,
  PreflightResponse,
  RelationCreatePayload,
  ReportAuditResult,
  StockLookupResult,
  SyncLog,
  SyncStatus,
  SystemDiagnostics,
  ThemeCompsResponse,
  ThemeDeleteResponse,
  ThemeGeneratePayload,
  ThemeGenerateResponse,
  ThemeGraph,
  ThemeSummary,
  ThesisCreatePayload,
  ThesisItem,
  ThesisUpdatePayload,
  TopologyRefreshCommitPayload,
  TopologyRefreshCommitResponse,
  TopologyRefreshPreviewResponse,
} from '../types/graph';
import { humanizeApiError } from '../utils/syncTaskHelper';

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
      detail = humanizeApiError(parsed, res.status);
    } catch {
      const txt = await res.text().catch(() => '');
      detail = txt && !txt.trim().startsWith('{') && !txt.includes('Traceback')
        ? txt.trim().slice(0, 120)
        : humanizeApiError(null, res.status);
    }
    throw new Error(detail);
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
  include_market?: boolean;
  financials_mode?: FinancialsRefreshMode;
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

export interface SubmitAsyncSyncResult {
  conflict: boolean;
  task_id: string;
  effective_slot?: 'MARKET' | 'FINANCIALS' | 'FULL_SYNC';
  task?: AsyncSyncTask;
  detail?: string;
  legacy_chained_financials?: {
    theme_slug?: string;
    stock_codes?: string[];
  };
}

export async function submitAsyncSyncTask(payload: {
  task_type: 'MARKET' | 'FINANCIALS' | 'FULL_SYNC';
  theme_slug?: string;
  stock_codes?: string[];
  include_market?: boolean;
  financials_mode?: FinancialsRefreshMode;
}): Promise<SubmitAsyncSyncResult> {
  const res = await fetch(`${API_BASE}/tasks/sync`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });

  // Seamless fallback if user's running backend instance hasn't been restarted for FULL_SYNC yet
  if (res.status === 422 && payload.task_type === 'FULL_SYNC') {
    const wantMarket = payload.include_market !== false;
    const wantFin = (payload.financials_mode ?? 'MISSING_ONLY') !== 'SKIP';
    if (wantMarket) {
      const fb = await submitAsyncSyncTask({
        task_type: 'MARKET',
        theme_slug: payload.theme_slug,
        stock_codes: payload.stock_codes,
      });
      return {
        ...fb,
        effective_slot: 'MARKET',
        legacy_chained_financials: wantFin
          ? { theme_slug: payload.theme_slug, stock_codes: payload.stock_codes }
          : undefined,
      };
    }
    if (wantFin) {
      const fb = await submitAsyncSyncTask({
        task_type: 'FINANCIALS',
        theme_slug: payload.theme_slug,
        stock_codes: payload.stock_codes,
      });
      return { ...fb, effective_slot: 'FINANCIALS' };
    }
  }

  if (res.status === 409) {
    const parsed = await res.json().catch(() => ({}));
    if (typeof parsed?.active_task_id === 'string' && parsed.active_task_id) {
      return {
        conflict: true,
        task_id: parsed.active_task_id,
        detail: typeof parsed.detail === 'string' ? parsed.detail : '同步任务正在运行中',
      };
    }
    throw new Error(typeof parsed?.detail === 'string' ? parsed.detail : '同步任务正在运行中');
  }
  if (!res.ok) {
    let detail = '';
    try {
      const parsed = await res.json();
      detail = humanizeApiError(parsed, res.status);
    } catch {
      detail = humanizeApiError(null, res.status);
    }
    throw new Error(detail);
  }
  const task = (await res.json()) as AsyncSyncTask;
  return { conflict: false, task_id: task.task_id, effective_slot: payload.task_type, task };
}

export function fetchAsyncTask(taskId: string): Promise<AsyncSyncTask> {
  return requestJson<AsyncSyncTask>(`/tasks/${encodeURIComponent(taskId)}`);
}

export function fetchActiveTasks(): Promise<AsyncSyncTask[]> {
  return requestJson<AsyncSyncTask[]>('/tasks/active');
}

export function fetchSystemDiagnostics(): Promise<SystemDiagnostics> {
  return requestJson<SystemDiagnostics>('/system/diagnostics');
}

export function fetchEntityIntel(
  entityId: number,
  types: string[] = ['reports', 'news', 'disclosures', 'pre_st'],
  forceRefresh = false,
): Promise<EntityIntelResponse> {
  const params = new URLSearchParams();
  params.set('types', types.join(','));
  if (forceRefresh) params.set('force_refresh', 'true');
  return requestJson<EntityIntelResponse>(`/entities/${entityId}/intel?${params.toString()}`);
}

export function adoptResearchEvidence(
  slug: string,
  entityId: number,
  payload: AdoptEvidencePayload,
): Promise<AdoptEvidenceResponse> {
  return requestJson<AdoptEvidenceResponse>(
    `/themes/${encodeURIComponent(slug)}/entities/${entityId}/evidences/adopt`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
  );
}

export function fetchImportCapabilities(): Promise<ImportCapabilities> {
  return requestJson<ImportCapabilities>('/import/capabilities');
}

export function previewBulkImportText(slug: string, text: string): Promise<BulkImportPreviewResponse> {
  return requestJson<BulkImportPreviewResponse>(
    `/themes/${encodeURIComponent(slug)}/import/preview-text`,
    {
      method: 'POST',
      body: JSON.stringify({ text }),
    },
  );
}

async function uploadMultipart<T>(path: string, file: File): Promise<T> {
  const form = new FormData();
  form.append('file', file);
  const res = await fetch(`${API_BASE}${path}`, {
    method: 'POST',
    body: form,
  });
  if (!res.ok) {
    let detail = '';
    try {
      const parsed = await res.json();
      detail = humanizeApiError(parsed, res.status, '文件上传解析失败，请检查文件格式后重试');
    } catch {
      detail = humanizeApiError(null, res.status, '文件上传解析失败，请检查文件格式后重试');
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export function previewBulkImportFile(slug: string, file: File): Promise<BulkImportPreviewResponse> {
  return uploadMultipart<BulkImportPreviewResponse>(
    `/themes/${encodeURIComponent(slug)}/import/preview-file`,
    file,
  );
}

export function previewBulkImportImage(slug: string, file: File): Promise<BulkImportPreviewResponse> {
  return uploadMultipart<BulkImportPreviewResponse>(
    `/themes/${encodeURIComponent(slug)}/import/preview-image`,
    file,
  );
}

export function commitBulkImport(
  slug: string,
  payload: BulkImportCommitPayload,
): Promise<BulkImportCommitResponse> {
  return requestJson<BulkImportCommitResponse>(
    `/themes/${encodeURIComponent(slug)}/import/commit`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
  );
}

export function fetchEntityCrossThemes(
  entityId: number,
  includeExternal = false,
  forceRefresh = false,
): Promise<EntityCrossThemesResponse> {
  const params = new URLSearchParams();
  if (includeExternal) params.set('include_external', 'true');
  if (forceRefresh) params.set('force_refresh', 'true');
  const qs = params.toString();
  return requestJson<EntityCrossThemesResponse>(
    `/entities/${entityId}/cross-themes${qs ? `?${qs}` : ''}`,
  );
}

export function fetchThemeComps(
  slug: string,
  opts?: { sub_segment?: string; layer_code?: string; entity_ids?: number[] },
): Promise<ThemeCompsResponse> {
  const params = new URLSearchParams();
  if (opts?.sub_segment) params.set('sub_segment', opts.sub_segment);
  if (opts?.layer_code) params.set('layer_code', opts.layer_code);
  if (opts?.entity_ids && opts.entity_ids.length > 0) {
    params.set('entity_ids', opts.entity_ids.join(','));
  }
  const qs = params.toString();
  return requestJson<ThemeCompsResponse>(
    `/themes/${encodeURIComponent(slug)}/comps${qs ? `?${qs}` : ''}`,
  );
}

export function fetchEntityTheses(slug: string, entityId: number): Promise<ThesisItem[]> {
  return requestJson<ThesisItem[]>(
    `/themes/${encodeURIComponent(slug)}/entities/${entityId}/theses`,
  );
}

export function createEntityThesis(
  slug: string,
  entityId: number,
  payload: ThesisCreatePayload,
): Promise<ThesisItem> {
  return requestJson<ThesisItem>(
    `/themes/${encodeURIComponent(slug)}/entities/${entityId}/theses`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
  );
}

export function triggerThesisReview(thesisId: number): Promise<ThesisItem> {
  return requestJson<ThesisItem>(`/theses/${thesisId}/review`, {
    method: 'POST',
  });
}

export function updateThesis(
  thesisId: number,
  payload: ThesisUpdatePayload,
): Promise<ThesisItem> {
  return requestJson<ThesisItem>(`/theses/${thesisId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function deleteThesis(thesisId: number): Promise<void> {
  return requestJson<void>(`/theses/${thesisId}`, {
    method: 'DELETE',
  });
}

export function fetchAiCapabilities(): Promise<AiCapabilities> {
  return requestJson<AiCapabilities>('/ai/capabilities');
}

export function auditEntityReportText(
  slug: string,
  entityId: number,
  text: string,
): Promise<ReportAuditResult> {
  return requestJson<ReportAuditResult>(
    `/themes/${encodeURIComponent(slug)}/entities/${entityId}/audit-text`,
    {
      method: 'POST',
      body: JSON.stringify({ text }),
    },
  );
}

export function extractAiResearchDraft(
  slug: string,
  entityId: number,
  text: string,
  sourceTitle?: string,
): Promise<AiExtractResponse> {
  return requestJson<AiExtractResponse>(
    `/themes/${encodeURIComponent(slug)}/entities/${entityId}/ai-extract`,
    {
      method: 'POST',
      body: JSON.stringify({ text, source_title: sourceTitle ?? null }),
    },
  );
}

export function extractAiResearchDraftPdf(
  slug: string,
  entityId: number,
  file: File,
): Promise<AiExtractResponse> {
  return uploadMultipart<AiExtractResponse>(
    `/themes/${encodeURIComponent(slug)}/entities/${entityId}/ai-extract-pdf`,
    file,
  );
}

export function applyAiResearchDraft(
  slug: string,
  entityId: number,
  draft: AiExtractedDraft,
  forceOverrideLocked = false,
): Promise<AiApplyDraftResponse> {
  return requestJson<AiApplyDraftResponse>(
    `/themes/${encodeURIComponent(slug)}/entities/${entityId}/ai-apply`,
    {
      method: 'POST',
      body: JSON.stringify({ draft, force_override_locked: forceOverrideLocked }),
    },
  );
}

export function previewTopologyRefresh(
  slug: string,
  forceCompare = false,
): Promise<TopologyRefreshPreviewResponse> {
  return requestJson<TopologyRefreshPreviewResponse>(
    `/themes/${encodeURIComponent(slug)}/topology/refresh-preview`,
    {
      method: 'POST',
      body: JSON.stringify({ force_compare: forceCompare }),
    },
  );
}

export function commitTopologyRefresh(
  slug: string,
  payload: TopologyRefreshCommitPayload,
): Promise<TopologyRefreshCommitResponse> {
  return requestJson<TopologyRefreshCommitResponse>(
    `/themes/${encodeURIComponent(slug)}/topology/refresh-commit`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
  );
}

export function patchEntityHealthStatus(
  slug: string,
  entityId: number,
  healthStatus: 'HEALTHY' | 'VERIFIED_KEEP' = 'VERIFIED_KEEP',
): Promise<EntityHealthPatchResponse> {
  return requestJson<EntityHealthPatchResponse>(
    `/themes/${encodeURIComponent(slug)}/entities/${entityId}/health`,
    {
      method: 'PATCH',
      body: JSON.stringify({ health_status: healthStatus }),
    },
  );
}
