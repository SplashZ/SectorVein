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

export type SyncTaskSlot = 'MARKET' | 'FINANCIALS' | 'FULL_SYNC';

export function formatTaskProgressLabel(task: AsyncSyncTask): string {
  const kind =
    task.task_type === 'FULL_SYNC'
      ? '全链更新'
      : task.task_type === 'FINANCIALS'
        ? '财报同步'
        : '行情同步';
  if (task.total_count > 0) {
    const suffix = task.current_item ? ` · ${task.current_item}` : '';
    return `${kind} ${task.completed_count}/${task.total_count}${suffix}`;
  }
  return `${kind}中${task.current_item ? ` · ${task.current_item}` : '...'}`;
}

export function loadStoredTaskIds(storage?: Storage | null): Partial<Record<SyncTaskSlot, string>> {
  const target = storage ?? (typeof window !== 'undefined' ? window.sessionStorage : null);
  if (!target) return {};
  try {
    const raw = target.getItem(ACTIVE_SYNC_STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object') return {};
    const out: Partial<Record<SyncTaskSlot, string>> = {};
    if (typeof parsed.MARKET === 'string' && parsed.MARKET) out.MARKET = parsed.MARKET;
    if (typeof parsed.FINANCIALS === 'string' && parsed.FINANCIALS) out.FINANCIALS = parsed.FINANCIALS;
    if (typeof parsed.FULL_SYNC === 'string' && parsed.FULL_SYNC) out.FULL_SYNC = parsed.FULL_SYNC;
    return out;
  } catch {
    return {};
  }
}

export function saveStoredTaskId(
  taskType: SyncTaskSlot,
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

/**
 * Sanitize FastAPI / HTTP error payloads into concise Chinese summaries so raw Pydantic
 * JSON dumps (`{"detail":[{"type":"literal_error",...}]}`) or Python class names never leak into UI Toasts.
 */
export function humanizeApiError(
  parsed: unknown,
  status: number,
  fallbackMessage = '请求处理未成功，请稍后重试',
): string {
  if (parsed && typeof parsed === 'object') {
    const detail = (parsed as { detail?: unknown }).detail;
    if (typeof detail === 'string' && detail.trim()) {
      const text = detail.trim();
      if (!text.startsWith('[{') && !text.startsWith('{"') && !text.includes('Traceback')) {
        return text;
      }
    }
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { type?: string; msg?: string; loc?: unknown[] } | undefined;
      const errType = String(first?.type ?? '');
      const rawMsg = String(first?.msg ?? '');
      if (errType === 'literal_error') {
        return '运行中的后端服务尚未加载最新代码，请重启后端服务后重试';
      }
      if (/[\u4e00-\u9fff]/.test(rawMsg)) {
        return rawMsg.replace(/^Value error,\s*/i, '').trim();
      }
      const field =
        Array.isArray(first?.loc) && first.loc.length > 0
          ? String(first.loc[first.loc.length - 1])
          : '';
      return field
        ? `提交参数（${field}）格式不符合要求，请检查后重试`
        : '提交参数未通过格式校验，请检查输入内容后重试';
    }
  }
  if (status === 422) return '提交参数未通过校验，请检查输入内容后重试';
  if (status === 502 || status === 503 || status === 504) {
    return '外部数据源响应超时或暂时受限，请稍后重试';
  }
  if (status >= 500) return '后端服务处理异常，可在「系统健康与源诊断」查看详情';
  return fallbackMessage;
}
