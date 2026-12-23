import { useCallback, useEffect, useRef, useState } from 'react';
import {
  fetchActiveTasks,
  fetchAsyncTask,
  submitAsyncSyncTask,
  type SyncTriggerPayload,
} from '../api/client';
import type { AsyncSyncTask } from '../types/graph';
import {
  isTerminalTaskStatus,
  loadStoredTaskIds,
  saveStoredTaskId,
} from '../utils/syncTaskHelper';

type SyncKind = 'MARKET' | 'FINANCIALS';

interface UseSyncTasksOptions {
  onTaskFinished: (task: AsyncSyncTask) => void | Promise<void>;
  onNotify: (tone: 'success' | 'warning' | 'error', text: string) => void;
}

interface TaskHandles {
  eventSource?: EventSource;
  pollTimer?: number;
}

export function useSyncTasks({ onTaskFinished, onNotify }: UseSyncTasksOptions) {
  const [tasks, setTasks] = useState<Partial<Record<SyncKind, AsyncSyncTask>>>({});
  const handlesRef = useRef<Partial<Record<SyncKind, TaskHandles>>>({});
  const onFinishedRef = useRef(onTaskFinished);
  const onNotifyRef = useRef(onNotify);
  onFinishedRef.current = onTaskFinished;
  onNotifyRef.current = onNotify;

  const cleanupTaskHandle = useCallback((kind: SyncKind) => {
    const h = handlesRef.current[kind];
    if (!h) return;
    if (h.eventSource) {
      h.eventSource.close();
    }
    if (h.pollTimer !== undefined) {
      window.clearInterval(h.pollTimer);
    }
    delete handlesRef.current[kind];
  }, []);

  const handleTaskUpdate = useCallback(
    (kind: SyncKind, task: AsyncSyncTask) => {
      if (isTerminalTaskStatus(task.status)) {
        cleanupTaskHandle(kind);
        saveStoredTaskId(kind, null);
        setTasks((prev) => {
          const next = { ...prev };
          delete next[kind];
          return next;
        });
        void onFinishedRef.current(task);
      } else {
        setTasks((prev) => ({ ...prev, [kind]: task }));
      }
    },
    [cleanupTaskHandle],
  );

  const startPollingFallback = useCallback(
    (kind: SyncKind, taskId: string) => {
      cleanupTaskHandle(kind);
      const pollOnce = async () => {
        try {
          const snap = await fetchAsyncTask(taskId);
          handleTaskUpdate(kind, snap);
        } catch {
          // Stop polling if task disappeared (e.g. DB reset)
          cleanupTaskHandle(kind);
          saveStoredTaskId(kind, null);
          setTasks((prev) => {
            const next = { ...prev };
            delete next[kind];
            return next;
          });
        }
      };
      void pollOnce();
      const timer = window.setInterval(() => {
        void pollOnce();
      }, 1500);
      handlesRef.current[kind] = { pollTimer: timer };
    },
    [cleanupTaskHandle, handleTaskUpdate],
  );

  const attachToTask = useCallback(
    (kind: SyncKind, taskId: string, initialTask?: AsyncSyncTask) => {
      cleanupTaskHandle(kind);
      saveStoredTaskId(kind, taskId);
      if (initialTask) {
        if (isTerminalTaskStatus(initialTask.status)) {
          handleTaskUpdate(kind, initialTask);
          return;
        }
        setTasks((prev) => ({ ...prev, [kind]: initialTask }));
      }

      if (typeof EventSource === 'undefined') {
        startPollingFallback(kind, taskId);
        return;
      }

      const es = new EventSource(`/api/tasks/${encodeURIComponent(taskId)}/stream`);
      handlesRef.current[kind] = { eventSource: es };

      const parseAndApply = (ev: MessageEvent) => {
        try {
          const parsed = JSON.parse(ev.data) as AsyncSyncTask;
          if (parsed && parsed.task_id) {
            handleTaskUpdate(kind, parsed);
          }
        } catch {
          // Ignore malformed frame
        }
      };

      es.addEventListener('snapshot', parseAndApply);
      es.addEventListener('progress', parseAndApply);
      es.addEventListener('completed', parseAndApply);
      es.addEventListener('failed', parseAndApply);
      es.onerror = () => {
        // Gracefully degrade to 1.5s REST polling if SSE connection drops or is buffered
        if (handlesRef.current[kind]?.eventSource === es) {
          startPollingFallback(kind, taskId);
        }
      };
    },
    [cleanupTaskHandle, handleTaskUpdate, startPollingFallback],
  );

  // Resume any in-flight tasks on initial mount (survives F5 hard refresh)
  useEffect(() => {
    let cancelled = false;
    const resume = async () => {
      const stored = loadStoredTaskIds();
      const seen = new Set<string>();

      try {
        const activeList = await fetchActiveTasks();
        if (cancelled) return;
        for (const item of activeList) {
          const kind: SyncKind = item.task_type === 'FINANCIALS' ? 'FINANCIALS' : 'MARKET';
          seen.add(kind);
          attachToTask(kind, item.task_id, item);
        }
      } catch {
        // Backend may still be booting; fall back to sessionStorage IDs below
      }

      for (const kind of ['MARKET', 'FINANCIALS'] as const) {
        const id = stored[kind];
        if (!id || seen.has(kind) || cancelled) continue;
        try {
          const snap = await fetchAsyncTask(id);
          if (cancelled) return;
          if (isTerminalTaskStatus(snap.status)) {
            saveStoredTaskId(kind, null);
          } else {
            attachToTask(kind, snap.task_id, snap);
          }
        } catch {
          saveStoredTaskId(kind, null);
        }
      }
    };

    void resume();
    return () => {
      cancelled = true;
      cleanupTaskHandle('MARKET');
      cleanupTaskHandle('FINANCIALS');
    };
  }, [attachToTask, cleanupTaskHandle]);

  const startSync = useCallback(
    async (kind: SyncKind, payload: SyncTriggerPayload = {}) => {
      try {
        const res = await submitAsyncSyncTask({
          task_type: kind,
          theme_slug: payload.theme_slug,
          stock_codes: payload.stock_codes,
        });
        if (res.conflict) {
          onNotifyRef.current('warning', res.detail || '同类同步任务正在进行中，已自动接入实时进度');
          attachToTask(kind, res.task_id);
        } else {
          attachToTask(kind, res.task_id, res.task);
        }
      } catch (err) {
        const label = kind === 'MARKET' ? '行情' : '财报';
        onNotifyRef.current(
          'error',
          `${label}同步启动失败：${err instanceof Error ? err.message : '网络异常'}`,
        );
      }
    },
    [attachToTask],
  );

  const marketTask = tasks.MARKET ?? null;
  const financialsTask = tasks.FINANCIALS ?? null;

  return {
    marketTask,
    financialsTask,
    isSyncingMarket: Boolean(marketTask),
    isSyncingFinancials: Boolean(financialsTask),
    startSync,
  };
}
