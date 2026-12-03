import type { EntityDetail, SyncStatus, ThemeGraph, ThemeSummary } from '../types/graph';

const API_BASE = '/api';

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`);
  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new Error(`API ${path} failed (${res.status}): ${text}`);
  }
  return (await res.json()) as T;
}

export function fetchThemes(): Promise<ThemeSummary[]> {
  return getJson<ThemeSummary[]>('/themes');
}

export function fetchThemeGraph(slug: string): Promise<ThemeGraph> {
  return getJson<ThemeGraph>(`/themes/${encodeURIComponent(slug)}/graph`);
}

export function fetchEntityDetail(slug: string, entityId: number): Promise<EntityDetail> {
  return getJson<EntityDetail>(`/themes/${encodeURIComponent(slug)}/entities/${entityId}`);
}

export function fetchSyncStatus(): Promise<SyncStatus> {
  return getJson<SyncStatus>('/sync/status');
}
