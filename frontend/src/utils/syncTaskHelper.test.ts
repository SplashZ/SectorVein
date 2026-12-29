import { describe, expect, it } from 'vitest';
import {
  computeTaskPercent,
  formatTaskProgressLabel,
  humanizeApiError,
  isTerminalTaskStatus,
  loadStoredTaskIds,
  saveStoredTaskId,
} from './syncTaskHelper';
import type { AsyncSyncTask } from '../types/graph';

function makeTask(partial: Partial<AsyncSyncTask> = {}): AsyncSyncTask {
  return {
    task_id: 'market_abc123',
    task_type: 'MARKET',
    theme_slug: 'huawei-ascend',
    status: 'RUNNING',
    total_count: 55,
    completed_count: 18,
    success_count: 18,
    failed_items: [],
    current_item: '英维克',
    provider_used: 'tencent_qt',
    message: '正在同步',
    created_at: null,
    started_at: null,
    finished_at: null,
    updated_at: null,
    ...partial,
  };
}

function createMemoryStorage(): Storage {
  const map = new Map<string, string>();
  return {
    get length() {
      return map.size;
    },
    clear() {
      map.clear();
    },
    getItem(key: string) {
      return map.get(key) ?? null;
    },
    key(index: number) {
      return Array.from(map.keys())[index] ?? null;
    },
    removeItem(key: string) {
      map.delete(key);
    },
    setItem(key: string, value: string) {
      map.set(key, value);
    },
  };
}

describe('syncTaskHelper', () => {
  it('identifies terminal statuses accurately', () => {
    expect(isTerminalTaskStatus('PENDING')).toBe(false);
    expect(isTerminalTaskStatus('RUNNING')).toBe(false);
    expect(isTerminalTaskStatus('SUCCESS')).toBe(true);
    expect(isTerminalTaskStatus('PARTIAL')).toBe(true);
    expect(isTerminalTaskStatus('FAILED')).toBe(true);
  });

  it('computes bounded progress percentages and human-readable labels', () => {
    expect(computeTaskPercent(makeTask({ total_count: 0, completed_count: 0 }))).toBe(8);
    expect(computeTaskPercent(makeTask({ total_count: 55, completed_count: 18 }))).toBe(33);
    expect(computeTaskPercent(makeTask({ status: 'SUCCESS', total_count: 55, completed_count: 55 }))).toBe(100);
    expect(formatTaskProgressLabel(makeTask())).toBe('行情同步 18/55 · 英维克');
    expect(
      formatTaskProgressLabel(makeTask({ task_type: 'FINANCIALS', total_count: 0, current_item: '准备中' })),
    ).toBe('财报同步中 · 准备中');
    expect(
      formatTaskProgressLabel(
        makeTask({
          task_type: 'FULL_SYNC',
          total_count: 10,
          completed_count: 4,
          current_item: '[阶段1/2 行情] 神州数码',
        }),
      ),
    ).toBe('全链更新 4/10 · [阶段1/2 行情] 神州数码');
  });

  it('persists and clears active task IDs safely for F5 recovery (including FULL_SYNC)', () => {
    const store = createMemoryStorage();
    saveStoredTaskId('MARKET', 'market_1', store);
    saveStoredTaskId('FINANCIALS', 'financials_2', store);
    saveStoredTaskId('FULL_SYNC', 'full_sync_3', store);
    expect(loadStoredTaskIds(store)).toEqual({
      MARKET: 'market_1',
      FINANCIALS: 'financials_2',
      FULL_SYNC: 'full_sync_3',
    });

    saveStoredTaskId('MARKET', null, store);
    saveStoredTaskId('FULL_SYNC', null, store);
    expect(loadStoredTaskIds(store)).toEqual({ FINANCIALS: 'financials_2' });

    saveStoredTaskId('FINANCIALS', null, store);
    expect(loadStoredTaskIds(store)).toEqual({});
  });

  it('humanizes FastAPI 422 Pydantic literal_error arrays into clean Chinese without raw JSON leaks', () => {
    const raw422 = {
      detail: [
        {
          type: 'literal_error',
          loc: ['body', 'task_type'],
          msg: "Input should be 'MARKET' or 'FINANCIALS'",
          input: 'FULL_SYNC',
        },
      ],
    };
    const msg = humanizeApiError(raw422, 422);
    expect(msg).not.toContain('literal_error');
    expect(msg).not.toContain('{');
    expect(msg).toContain('重启后端');

    const chineseValErr = {
      detail: [{ type: 'value_error', loc: ['body', 'report_period'], msg: 'Value error, 季度报告期格式必须为 YYYYQ1~YYYYQ4' }],
    };
    expect(humanizeApiError(chineseValErr, 422)).toBe('季度报告期格式必须为 YYYYQ1~YYYYQ4');
  });
});
