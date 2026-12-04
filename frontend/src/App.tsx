import { useCallback, useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ReactFlowProvider } from '@xyflow/react';
import { AlertCircle, AlertTriangle, CheckCircle2, Radio, X } from 'lucide-react';
import {
  fetchSyncStatus,
  fetchThemeGraph,
  triggerFinancialsSync,
  triggerMarketSync,
  type SyncTriggerPayload,
} from './api/client';
import { StockDetailDrawer } from './components/drawer/StockDetailDrawer';
import { SupplyChainCanvas } from './components/graph/SupplyChainCanvas';
import { TopToolbar } from './components/layout/TopToolbar';
import { AddEntityModal } from './components/modals/AddEntityModal';
import type { EntityDetail, GraphNodeData, QuickFilter, SyncLog } from './types/graph';
import { formatSyncTimestamp } from './utils/financialFormat';
import { MAX_VISIBLE_PER_SEGMENT, makeSegmentKey } from './utils/graphLayout';
import { computeHighlightState, filterGraph } from './utils/graphTraversal';

const DEFAULT_THEME_SLUG = 'huawei-ascend';

interface ToastNotice {
  tone: 'success' | 'warning' | 'error';
  text: string;
}

export function App() {
  const queryClient = useQueryClient();
  const [selectedEntityId, setSelectedEntityId] = useState<number | null>(null);
  const [filter, setFilter] = useState<QuickFilter>('ALL');
  const [expandedSegments, setExpandedSegments] = useState<Set<string>>(() => new Set());
  const [resetSignal, setResetSignal] = useState(0);
  const [toast, setToast] = useState<ToastNotice | null>(null);
  const [showAddModal, setShowAddModal] = useState(false);

  const handleNotify = useCallback((tone: ToastNotice['tone'], text: string) => {
    setToast({ tone, text });
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 5000);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const {
    data: graph,
    isLoading,
    error,
  } = useQuery({
    queryKey: ['theme-graph', DEFAULT_THEME_SLUG],
    queryFn: () => fetchThemeGraph(DEFAULT_THEME_SLUG),
  });

  const { data: syncStatus } = useQuery({
    queryKey: ['sync-status'],
    queryFn: fetchSyncStatus,
  });

  const handleSyncFinished = useCallback(
    async (res: SyncLog) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['theme-graph', DEFAULT_THEME_SLUG] }),
        queryClient.invalidateQueries({ queryKey: ['entity-detail'] }),
        queryClient.invalidateQueries({ queryKey: ['sync-status'] }),
      ]);
      const tone: ToastNotice['tone'] =
        res.status === 'SUCCESS' ? 'success' : res.status === 'PARTIAL' ? 'warning' : 'error';
      setToast({ tone, text: res.message });
    },
    [queryClient],
  );

  const marketSyncMutation = useMutation({
    mutationFn: (payload: SyncTriggerPayload) => triggerMarketSync(payload),
    onSuccess: handleSyncFinished,
    onError: (err) => {
      setToast({
        tone: 'error',
        text: `行情同步请求失败：${err instanceof Error ? err.message : '网络异常'}`,
      });
    },
  });

  const financialsSyncMutation = useMutation({
    mutationFn: (payload: SyncTriggerPayload) => triggerFinancialsSync(payload),
    onSuccess: handleSyncFinished,
    onError: (err) => {
      setToast({
        tone: 'error',
        text: `财报同步请求失败：${err instanceof Error ? err.message : '网络异常'}`,
      });
    },
  });

  const filtered = useMemo(() => {
    if (!graph) return { nodes: [], edges: [] };
    return filterGraph(graph.nodes, graph.edges, filter, graph.theme.core_entity_id);
  }, [graph, filter]);

  const nodeMap = useMemo(() => {
    const map = new Map<number, GraphNodeData>();
    for (const n of graph?.nodes ?? []) {
      map.set(n.entity_id, n);
    }
    return map;
  }, [graph]);

  const effectiveSelectedId = useMemo(() => {
    if (selectedEntityId === null) return null;
    return filtered.nodes.some((n) => n.entity_id === selectedEntityId) ? selectedEntityId : null;
  }, [selectedEntityId, filtered.nodes]);

  const highlight = useMemo(
    () =>
      computeHighlightState(
        effectiveSelectedId,
        filtered.nodes,
        filtered.edges,
        graph?.theme.core_entity_id ?? null,
      ),
    [effectiveSelectedId, filtered.nodes, filtered.edges, graph?.theme.core_entity_id],
  );

  const handleToggleSegment = useCallback((segmentKey: string) => {
    setExpandedSegments((prev) => {
      const next = new Set(prev);
      if (next.has(segmentKey)) {
        next.delete(segmentKey);
      } else {
        next.add(segmentKey);
      }
      return next;
    });
  }, []);

  // Selecting an entity via search or drawer automatically reveals its segment if collapsed
  const handleSelectEntity = useCallback(
    (entityId: number | null) => {
      if (entityId !== null) {
        const target = nodeMap.get(entityId);
        if (target) {
          if (!filtered.nodes.some((n) => n.entity_id === entityId)) {
            setFilter('ALL');
          }
          if (target.segment_total > MAX_VISIBLE_PER_SEGMENT) {
            const segKey = makeSegmentKey(target.layer_code, target.sub_segment);
            setExpandedSegments((prev) => {
              if (prev.has(segKey)) return prev;
              const next = new Set(prev);
              next.add(segKey);
              return next;
            });
          }
        }
      }
      setSelectedEntityId(entityId);
    },
    [nodeMap, filtered.nodes],
  );

  const handleResetView = useCallback(() => {
    setSelectedEntityId(null);
    setResetSignal((n) => n + 1);
  }, []);

  const handleSyncAllMarket = useCallback(() => {
    marketSyncMutation.mutate({ theme_slug: DEFAULT_THEME_SLUG });
  }, [marketSyncMutation]);

  const handleSyncAllFinancials = useCallback(() => {
    financialsSyncMutation.mutate({ theme_slug: DEFAULT_THEME_SLUG });
  }, [financialsSyncMutation]);

  const handleSyncStockMarket = useCallback(
    (stockCode: string) => {
      marketSyncMutation.mutate({ theme_slug: DEFAULT_THEME_SLUG, stock_codes: [stockCode] });
    },
    [marketSyncMutation],
  );

  const handleSyncStockFinancials = useCallback(
    (stockCode: string) => {
      financialsSyncMutation.mutate({ theme_slug: DEFAULT_THEME_SLUG, stock_codes: [stockCode] });
    },
    [financialsSyncMutation],
  );

  const handleEntityCreated = useCallback(
    async (created: EntityDetail) => {
      setShowAddModal(false);
      await queryClient.invalidateQueries({ queryKey: ['theme-graph', DEFAULT_THEME_SLUG] });
      setFilter('ALL');
      setSelectedEntityId(created.entity_id);
      setToast({
        tone: 'success',
        text: `已建档入图：${created.name}${created.stock_code ? ` (${created.stock_code})` : ''}`,
      });
    },
    [queryClient],
  );

  const marketLog = syncStatus?.market ?? null;
  const finLog = syncStatus?.financials ?? null;
  const hasSyncAlert =
    marketLog?.status === 'FAILED' ||
    marketLog?.status === 'PARTIAL' ||
    finLog?.status === 'FAILED' ||
    finLog?.status === 'PARTIAL';

  if (isLoading) {
    return (
      <div className="flex h-full w-full items-center justify-center bg-canvas text-[13px] text-slate-500">
        正在加载华为昇腾产业链图谱...
      </div>
    );
  }

  if (error || !graph) {
    return (
      <div className="flex h-full w-full items-center justify-center bg-canvas p-6">
        <div className="max-w-md rounded-2xl border border-red-200 bg-white p-6 shadow-card">
          <div className="flex items-center gap-2 text-[14px] font-semibold text-red-600">
            <AlertCircle className="h-4 w-4" />
            图谱服务连接失败
          </div>
          <p className="mt-2 text-[12px] leading-relaxed text-ink-secondary">
            {error instanceof Error ? error.message : '无法加载主题数据，请检查后端 FastAPI 服务是否已启动。'}
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full w-full flex-col overflow-hidden bg-canvas">
      <TopToolbar
        theme={graph.theme}
        nodes={graph.nodes}
        filter={filter}
        isSyncingMarket={marketSyncMutation.isPending}
        isSyncingFinancials={financialsSyncMutation.isPending}
        onFilterChange={setFilter}
        onSelectNode={handleSelectEntity}
        onResetView={handleResetView}
        onOpenAddEntity={() => setShowAddModal(true)}
        onSyncMarket={handleSyncAllMarket}
        onSyncFinancials={handleSyncAllFinancials}
      />

      <main className="relative flex-1 overflow-hidden">
        <ReactFlowProvider>
          <SupplyChainCanvas
            layers={graph.layers}
            nodes={filtered.nodes}
            edges={filtered.edges}
            selectedEntityId={effectiveSelectedId}
            highlight={highlight}
            expandedSegments={expandedSegments}
            resetSignal={resetSignal}
            onToggleSegment={handleToggleSegment}
            onSelectEntity={handleSelectEntity}
          />
        </ReactFlowProvider>

        {/* Sync result editorial toast */}
        {toast && (
          <div
            data-testid="sync-toast"
            className={[
              'fixed left-1/2 top-[68px] z-50 flex max-w-xl -translate-x-1/2 items-center gap-2 rounded-xl border px-3.5 py-2 text-[12px] font-medium shadow-lg backdrop-blur-md',
              toast.tone === 'success'
                ? 'border-emerald-200 bg-white/95 text-emerald-800'
                : toast.tone === 'warning'
                  ? 'border-amber-200 bg-amber-50/95 text-amber-800'
                  : 'border-red-200 bg-red-50/95 text-red-700',
            ].join(' ')}
          >
            {toast.tone === 'success' ? (
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
            ) : toast.tone === 'warning' ? (
              <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
            ) : (
              <AlertCircle className="h-4 w-4 shrink-0 text-red-600" />
            )}
            <span className="leading-snug">{toast.text}</span>
            <button
              type="button"
              onClick={() => setToast(null)}
              aria-label="关闭通知"
              className="ml-1 rounded p-0.5 opacity-60 hover:opacity-100"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )}

        {/* Bottom-right live sync status pill */}
        <div
          data-testid="sync-status-pill"
          style={{
            right: effectiveSelectedId !== null ? 456 : 16,
            transition: 'right 220ms cubic-bezier(0.22, 1, 0.36, 1)',
          }}
          title={
            [
              marketLog ? `行情：${marketLog.message}（源：${marketLog.provider_used}）` : '行情尚未同步',
              finLog ? `财报：${finLog.message}（源：${finLog.provider_used}）` : '财报尚未同步',
            ].join('\n')
          }
          className={[
            'fixed bottom-4 z-20 flex items-center gap-2 rounded-full border px-3 py-1.5 text-[11px] shadow-sm backdrop-blur-sm',
            hasSyncAlert
              ? 'border-red-200/90 bg-red-50/95 text-red-700'
              : 'border-slate-200/90 bg-white/92 text-ink-secondary',
          ].join(' ')}
        >
          {hasSyncAlert ? (
            <AlertTriangle className="h-3 w-3 shrink-0 text-red-500" />
          ) : (
            <Radio className="h-3 w-3 shrink-0 text-emerald-500" />
          )}
          <span className="tabular-nums">
            {marketLog?.finished_at ? (
              <>
                行情 {formatSyncTimestamp(marketLog.finished_at)}
                {finLog?.finished_at ? ` · 财报 ${formatSyncTimestamp(finLog.finished_at)}` : ''}
                {hasSyncAlert ? '（存在同步异常）' : ''}
              </>
            ) : (
              '尚未同步实盘行情 · 可点右上角同步'
            )}
          </span>
        </div>

        {effectiveSelectedId !== null && (
          <StockDetailDrawer
            themeSlug={graph.theme.slug}
            entityId={effectiveSelectedId}
            corePaths={highlight.corePaths}
            nodeMap={nodeMap}
            isSyncingMarket={marketSyncMutation.isPending}
            isSyncingFinancials={financialsSyncMutation.isPending}
            onSyncStockMarket={handleSyncStockMarket}
            onSyncStockFinancials={handleSyncStockFinancials}
            onNotify={handleNotify}
            onEntityDeleted={() => setSelectedEntityId(null)}
            onClose={() => setSelectedEntityId(null)}
            onSelectEntity={handleSelectEntity}
          />
        )}

        {showAddModal && (
          <AddEntityModal
            themeSlug={graph.theme.slug}
            coreEntityId={graph.theme.core_entity_id}
            nodes={graph.nodes}
            onClose={() => setShowAddModal(false)}
            onCreated={handleEntityCreated}
          />
        )}
      </main>
    </div>
  );
}

export default App;
