import type { EntityDetail, SyncLog, SyncStatus, ThemeGraph, ThemeSummary } from '../types/graph';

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
    const text = await res.text().catch(() => '');
    throw new Error(`API ${path} failed (${res.status}): ${text}`);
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
