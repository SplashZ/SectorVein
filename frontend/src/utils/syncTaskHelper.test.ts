import { describe, expect, it } from 'vitest';
import {
  computeTaskPercent,
  formatTaskProgressLabel,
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
  });

  it('persists and clears active task IDs safely for F5 recovery', () => {
    const store = createMemoryStorage();
    saveStoredTaskId('MARKET', 'market_1', store);
    saveStoredTaskId('FINANCIALS', 'financials_2', store);
    expect(loadStoredTaskIds(store)).toEqual({ MARKET: 'market_1', FINANCIALS: 'financials_2' });

    saveStoredTaskId('MARKET', null, store);
    expect(loadStoredTaskIds(store)).toEqual({ FINANCIALS: 'financials_2' });

    saveStoredTaskId('FINANCIALS', null, store);
    expect(loadStoredTaskIds(store)).toEqual({});
  });
});
