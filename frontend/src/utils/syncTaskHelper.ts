import type { AsyncSyncTask } from '../types/graph';

export const ACTIVE_SYNC_STORAGE_KEY = 'sectorvein.active_sync_tasks.v1';

const TERMINAL_STATUSES = new Set(['SUCCESS', 'PARTIAL', 'FAILED']);

export function isTerminalTaskStatus(status: string | null | undefined): boolean {
  if (!status) return false;
  return TERMINAL_STATUSES.has(status.toUpperCase());
}

export function computeTaskPercent(task: Pick<AsyncSyncTask, 'total_count' | 'completed_count' | 'status'>): number {
  if (isTerminalTaskStatus(task.status)) return 100;
  if (!task.total_count || task.total_count <= 0) return 8;
  const raw = Math.round((task.completed_count / task.total_count) * 100);
  return Math.max(5, Math.min(99, raw));
}

export function formatTaskProgressLabel(task: AsyncSyncTask): string {
  const kind = task.task_type === 'FINANCIALS' ? '财报' : '行情';
  if (task.total_count > 0) {
    const suffix = task.current_item ? ` · ${task.current_item}` : '';
    return `${kind}同步 ${task.completed_count}/${task.total_count}${suffix}`;
  }
  return `${kind}同步中${task.current_item ? ` · ${task.current_item}` : '...'}`;
}

export function loadStoredTaskIds(storage?: Storage | null): Partial<Record<'MARKET' | 'FINANCIALS', string>> {
  const target = storage ?? (typeof window !== 'undefined' ? window.sessionStorage : null);
  if (!target) return {};
  try {
    const raw = target.getItem(ACTIVE_SYNC_STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object') return {};
    const out: Partial<Record<'MARKET' | 'FINANCIALS', string>> = {};
    if (typeof parsed.MARKET === 'string' && parsed.MARKET) out.MARKET = parsed.MARKET;
    if (typeof parsed.FINANCIALS === 'string' && parsed.FINANCIALS) out.FINANCIALS = parsed.FINANCIALS;
    return out;
  } catch {
    return {};
  }
}

export function saveStoredTaskId(
  taskType: 'MARKET' | 'FINANCIALS',
  taskId: string | null,
  storage?: Storage | null,
): void {
  const target = storage ?? (typeof window !== 'undefined' ? window.sessionStorage : null);
  if (!target) return;
  try {
    const current = loadStoredTaskIds(target);
    if (taskId) {
      current[taskType] = taskId;
    } else {
      delete current[taskType];
    }
    if (Object.keys(current).length === 0) {
      target.removeItem(ACTIVE_SYNC_STORAGE_KEY);
    } else {
      target.setItem(ACTIVE_SYNC_STORAGE_KEY, JSON.stringify(current));
    }
  } catch {
    // Ignore storage quota or private-mode restrictions
  }
}
