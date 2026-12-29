import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ReactFlowProvider } from '@xyflow/react';
import { AlertCircle, AlertTriangle, ArrowLeft, CheckCircle2, GitBranch, Loader2, Radio, X } from 'lucide-react';
import { fetchSyncStatus, fetchThemeGraph, fetchThemes, previewTopologyRefresh } from './api/client';
import { StockDetailDrawer } from './components/drawer/StockDetailDrawer';
import { SupplyChainCanvas } from './components/graph/SupplyChainCanvas';
import { SectorHubPage } from './components/hub/SectorHubPage';
import { TopToolbar } from './components/layout/TopToolbar';
import { AddEntityModal } from './components/modals/AddEntityModal';
import { BulkImportModal } from './components/modals/BulkImportModal';
import { DiagnosticsModal } from './components/modals/DiagnosticsModal';
import { SegmentCompsModal } from './components/modals/SegmentCompsModal';
import { TopologyRefreshModal } from './components/modals/TopologyRefreshModal';
import { useSyncTasks } from './hooks/useSyncTask';
import type {
  AsyncSyncTask,
  BulkImportCommitResponse,
  EntityDetail,
  FullChainRefreshOptions,
  GraphNodeData,
  HeatmapMode,
  QuickFilter,
  TopologyRefreshCommitResponse,
  TopologyRefreshPreviewResponse,
} from './types/graph';
import { formatSyncTimestamp } from './utils/financialFormat';
import { MAX_VISIBLE_PER_SEGMENT, makeSegmentKey } from './utils/graphLayout';
import { computeHighlightState, filterGraph } from './utils/graphTraversal';
import { computeTaskPercent, formatTaskProgressLabel } from './utils/syncTaskHelper';
import { resolveTopologyFreshness } from './utils/topologyRefreshHelper';

interface ToastNotice {
  tone: 'success' | 'warning' | 'error';
  text: string;
}

function readThemeSlugFromUrl(): string | null {
  if (typeof window === 'undefined') return null;
  const params = new URLSearchParams(window.location.search);
  const slug = params.get('theme')?.trim();
  return slug || null;
}

function writeThemeSlugToUrl(slug: string | null) {
  if (typeof window === 'undefined') return;
  const url = new URL(window.location.href);
  if (slug) {
    url.searchParams.set('theme', slug);
  } else {
    url.searchParams.delete('theme');
  }
  window.history.pushState({ theme: slug }, '', url.toString());
}

interface PendingFullChainContext {
  themeSlug: string;
  themeName: string;
  options: FullChainRefreshOptions;
}

function describeFollowUpSync(opts: FullChainRefreshOptions | undefined): string | null {
  if (!opts) return null;
  const parts: string[] = [];
  if (opts.includeMarket) parts.push('同步全链行情');
  if (opts.financialsMode === 'MISSING_ONLY') parts.push('补齐缺失财报');
  else if (opts.financialsMode === 'ALL') parts.push('重刷全链财报');
  return parts.length > 0 ? parts.join(' + ') : null;
}

export function App() {
  const queryClient = useQueryClient();
  const [activeThemeSlug, setActiveThemeSlug] = useState<string | null>(() => readThemeSlugFromUrl());
  const [selectedEntityId, setSelectedEntityId] = useState<number | null>(null);
  const [filter, setFilter] = useState<QuickFilter>('ALL');
  const [heatmapMode, setHeatmapMode] = useState<HeatmapMode>('STANDARD');
  const [expandedSegments, setExpandedSegments] = useState<Set<string>>(() => new Set());
  const [resetSignal, setResetSignal] = useState(0);
  const [toast, setToast] = useState<ToastNotice | null>(null);
  const [showAddModal, setShowAddModal] = useState(false);
  const [showBulkImport, setShowBulkImport] = useState(false);
  const [compsModal, setCompsModal] = useState<{ open: boolean; subSegment: string | null }>({
    open: false,
    subSegment: null,
  });
  const [showDiagnostics, setShowDiagnostics] = useState(false);
  const [topologyPreview, setTopologyPreview] = useState<TopologyRefreshPreviewResponse | null>(null);
  const [pendingFullChain, setPendingFullChain] = useState<PendingFullChainContext | null>(null);
  const pendingFullChainRef = useRef<PendingFullChainContext | null>(null);

  const handleNotify = useCallback((tone: ToastNotice['tone'], text: string) => {
    setToast({ tone, text });
  }, []);

  useEffect(() => {
    const onPopState = () => {
      setActiveThemeSlug(readThemeSlugFromUrl());
      setSelectedEntityId(null);
      setFilter('ALL');
      setExpandedSegments(new Set());
      setShowAddModal(false);
      setShowBulkImport(false);
      pendingFullChainRef.current = null;
      setPendingFullChain(null);
      setTopologyPreview(null);
      setCompsModal({ open: false, subSegment: null });
      setHeatmapMode('STANDARD');
    };
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 5000);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const { data: themes = [], isLoading: isLoadingThemes } = useQuery({
    queryKey: ['themes'],
    queryFn: fetchThemes,
  });

  const {
    data: graph,
    isLoading: isLoadingGraph,
    error: graphError,
  } = useQuery({
    queryKey: ['theme-graph', activeThemeSlug],
    queryFn: () => fetchThemeGraph(activeThemeSlug!),
    enabled: Boolean(activeThemeSlug),
  });

  const { data: syncStatus } = useQuery({
    queryKey: ['sync-status'],
    queryFn: fetchSyncStatus,
    enabled: Boolean(activeThemeSlug),
  });

  useEffect(() => {
    if (!activeThemeSlug) {
      document.title = 'SectorVein · 产业链投研图谱工作台';
    } else if (graph?.theme?.name) {
      document.title = `SectorVein · ${graph.theme.name}`;
    }
  }, [activeThemeSlug, graph?.theme?.name]);

  const navigateToTheme = useCallback((slug: string | null) => {
    writeThemeSlugToUrl(slug);
    setActiveThemeSlug(slug);
    setSelectedEntityId(null);
    setFilter('ALL');
    setExpandedSegments(new Set());
    setShowAddModal(false);
    setShowBulkImport(false);
    pendingFullChainRef.current = null;
    setPendingFullChain(null);
    setTopologyPreview(null);
    setCompsModal({ open: false, subSegment: null });
    setHeatmapMode('STANDARD');
    setResetSignal((s) => s + 1);
  }, []);

  const handleSyncTaskFinished = useCallback(
    async (task: AsyncSyncTask) => {
      await Promise.all([
        activeThemeSlug
          ? queryClient.invalidateQueries({ queryKey: ['theme-graph', activeThemeSlug] })
          : Promise.resolve(),
        queryClient.invalidateQueries({ queryKey: ['themes'] }),
        queryClient.invalidateQueries({ queryKey: ['entity-detail'] }),
        queryClient.invalidateQueries({ queryKey: ['sync-status'] }),
        queryClient.invalidateQueries({ queryKey: ['system-diagnostics'] }),
        task.theme_slug && task.theme_slug !== activeThemeSlug
          ? queryClient.invalidateQueries({ queryKey: ['theme-graph', task.theme_slug] })
          : Promise.resolve(),
      ]);
      const tone: ToastNotice['tone'] =
        task.status === 'SUCCESS' ? 'success' : task.status === 'PARTIAL' ? 'warning' : 'error';
      setToast({ tone, text: task.message });
    },
    [queryClient, activeThemeSlug],
  );

  const {
    marketTask,
    financialsTask,
    fullSyncTask,
    isSyncingMarket,
    isSyncingFinancials,
    isSyncingFull,
    startSync,
  } = useSyncTasks({
    onTaskFinished: handleSyncTaskFinished,
    onNotify: handleNotify,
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

  useEffect(() => {
    if (effectiveSelectedId === null || !graph) return;
    const target = graph.nodes.find((n) => n.entity_id === effectiveSelectedId);
    if (!target || target.entity_type === 'CORE_ANCHOR' || target.segment_rank <= MAX_VISIBLE_PER_SEGMENT) {
      return;
    }
    const segKey = makeSegmentKey(target.layer_code, target.sub_segment);
    setExpandedSegments((prev) => {
      if (prev.has(segKey)) return prev;
      const next = new Set(prev);
      next.add(segKey);
      return next;
    });
  }, [effectiveSelectedId, graph]);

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

  const handleSelectEntity = useCallback(
    (entityId: number | null) => {
      if (entityId !== null && graph) {
        const target = graph.nodes.find((n) => n.entity_id === entityId);
        if (target && target.entity_type !== 'CORE_ANCHOR' && target.segment_rank > MAX_VISIBLE_PER_SEGMENT) {
          const segKey = makeSegmentKey(target.layer_code, target.sub_segment);
          setExpandedSegments((prev) => {
            if (prev.has(segKey)) return prev;
            const next = new Set(prev);
            next.add(segKey);
            return next;
          });
        }
      }
      setSelectedEntityId(entityId);
    },
    [graph],
  );

  const handleResetView = useCallback(() => {
    setSelectedEntityId(null);
    setResetSignal((s) => s + 1);
  }, []);

  const handleSyncAllMarket = useCallback(() => {
    if (!activeThemeSlug) return;
    void startSync('MARKET', { theme_slug: activeThemeSlug });
  }, [startSync, activeThemeSlug]);

  const handleSyncAllFinancials = useCallback(() => {
    if (!activeThemeSlug) return;
    void startSync('FINANCIALS', { theme_slug: activeThemeSlug });
  }, [startSync, activeThemeSlug]);

  const handleSyncStockMarket = useCallback(
    (stockCode: string) => {
      if (!activeThemeSlug) return;
      void startSync('MARKET', { theme_slug: activeThemeSlug, stock_codes: [stockCode] });
    },
    [startSync, activeThemeSlug],
  );

  const handleSyncStockFinancials = useCallback(
    (stockCode: string) => {
      if (!activeThemeSlug) return;
      void startSync('FINANCIALS', { theme_slug: activeThemeSlug, stock_codes: [stockCode] });
    },
    [startSync, activeThemeSlug],
  );

  const handleEntityCreated = useCallback(
    async (created: EntityDetail) => {
      setShowAddModal(false);
      await Promise.all([
        activeThemeSlug
          ? queryClient.invalidateQueries({ queryKey: ['theme-graph', activeThemeSlug] })
          : Promise.resolve(),
        queryClient.invalidateQueries({ queryKey: ['themes'] }),
      ]);
      setFilter('ALL');
      setSelectedEntityId(created.entity_id);
      setToast({
        tone: 'success',
        text: `已建档入图：${created.name}${created.stock_code ? ` (${created.stock_code})` : ''}`,
      });
    },
    [queryClient, activeThemeSlug],
  );

  const handleBulkImported = useCallback(
    async (res: BulkImportCommitResponse) => {
      setShowBulkImport(false);
      await Promise.all([
        activeThemeSlug
          ? queryClient.invalidateQueries({ queryKey: ['theme-graph', activeThemeSlug] })
          : Promise.resolve(),
        queryClient.invalidateQueries({ queryKey: ['themes'] }),
      ]);
      setFilter('ALL');
      if (res.created_entity_ids.length === 1) {
        setSelectedEntityId(res.created_entity_ids[0]);
      }
      setToast({
        tone: res.failed_items.length > 0 ? 'warning' : 'success',
        text: res.message,
      });
    },
    [queryClient, activeThemeSlug],
  );

  const launchFollowUpFullSync = useCallback(
    (ctx: PendingFullChainContext | null, prefixNotice?: string) => {
      if (!ctx) return false;
      const { themeSlug, options } = ctx;
      if (!options.includeMarket && options.financialsMode === 'SKIP') {
        return false;
      }
      if (prefixNotice) {
        setToast({ tone: 'success', text: prefixNotice });
      }
      void startSync('FULL_SYNC', {
        theme_slug: themeSlug,
        include_market: options.includeMarket,
        financials_mode: options.financialsMode,
      });
      return true;
    },
    [startSync],
  );

  const previewTopologyMutation = useMutation({
    mutationFn: (ctx: PendingFullChainContext) => previewTopologyRefresh(ctx.themeSlug, false),
    onSuccess: async (res, ctx) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['theme-graph', ctx.themeSlug] }),
        queryClient.invalidateQueries({ queryKey: ['themes'] }),
      ]);

      // Seamless passthrough when topology is already UP_TO_DATE (zero blocking modal!)
      if (res.decision === 'UP_TO_DATE') {
        pendingFullChainRef.current = null;
        setPendingFullChain(null);
        const followSummary = describeFollowUpSync(ctx.options);
        const checkedFmt = formatSyncTimestamp(res.checked_at);
        if (followSummary) {
          launchFollowUpFullSync(
            ctx,
            `「${ctx.themeName}」拓扑已核验最新（${checkedFmt}），正在自动${followSummary}...`,
          );
        } else {
          setToast({
            tone: 'success',
            text: `「${ctx.themeName}」已核验为最新拓扑（${checkedFmt}），无需变更`,
          });
        }
        return;
      }

      setTopologyPreview(res);
    },
    onError: (err) => {
      pendingFullChainRef.current = null;
      setPendingFullChain(null);
      setToast({
        tone: 'error',
        text: err instanceof Error ? err.message : '拉取产业链拓扑比对失败，请稍后重试',
      });
    },
  });

  const handleConfirmFullChainRefresh = useCallback(
    (options: FullChainRefreshOptions) => {
      if (!activeThemeSlug || !graph || previewTopologyMutation.isPending) return;
      const ctx: PendingFullChainContext = {
        themeSlug: activeThemeSlug,
        themeName: graph.theme.name,
        options,
      };
      pendingFullChainRef.current = ctx;
      setPendingFullChain(ctx);
      previewTopologyMutation.mutate(ctx);
    },
    [activeThemeSlug, graph, previewTopologyMutation],
  );

  const handleTopologyCommitted = useCallback(
    async (res: TopologyRefreshCommitResponse) => {
      const ctx = pendingFullChainRef.current;
      pendingFullChainRef.current = null;
      setPendingFullChain(null);
      setTopologyPreview(null);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['theme-graph', res.theme_slug] }),
        queryClient.invalidateQueries({ queryKey: ['themes'] }),
        queryClient.invalidateQueries({ queryKey: ['entity-detail'] }),
        queryClient.invalidateQueries({ queryKey: ['sync-status'] }),
      ]);
      const followSummary = describeFollowUpSync(ctx?.options);
      if (ctx && followSummary) {
        launchFollowUpFullSync(ctx, `${res.message}；正在自动${followSummary}...`);
      } else {
        setToast({
          tone: 'success',
          text: res.message,
        });
      }
    },
    [queryClient, launchFollowUpFullSync],
  );

  const handleSkipTopologyAndSync = useCallback(() => {
    const ctx = pendingFullChainRef.current;
    pendingFullChainRef.current = null;
    setPendingFullChain(null);
    setTopologyPreview(null);
    const followSummary = describeFollowUpSync(ctx?.options);
    if (ctx && followSummary) {
      launchFollowUpFullSync(ctx, `已保留现有图谱结构，正在后台${followSummary}...`);
    }
  }, [launchFollowUpFullSync]);

  const toastNode = toast && (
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
  );

  // View 1: Multi-Sector Landing Hub
  if (!activeThemeSlug) {
    return (
      <>
        <SectorHubPage
          themes={themes}
          isLoadingThemes={isLoadingThemes}
          onOpenTheme={(slug) => navigateToTheme(slug)}
          onNotify={handleNotify}
        />
        {toastNode}
      </>
    );
  }

  const marketLog = syncStatus?.market ?? null;
  const finLog = syncStatus?.financials ?? null;
  const hasSyncAlert =
    marketLog?.status === 'FAILED' ||
    marketLog?.status === 'PARTIAL' ||
    finLog?.status === 'FAILED' ||
    finLog?.status === 'PARTIAL';

  if (isLoadingGraph) {
    return (
      <div className="flex h-full w-full items-center justify-center bg-canvas text-[13px] text-slate-500">
        正在加载产业链图谱...
      </div>
    );
  }

  if (graphError || !graph) {
    return (
      <div className="flex h-full w-full items-center justify-center bg-canvas p-6">
        <div className="max-w-md rounded-2xl border border-red-200 bg-white p-6 shadow-card">
          <div className="flex items-center gap-2 text-[14px] font-semibold text-red-600">
            <AlertCircle className="h-4 w-4" />
            图谱加载失败
          </div>
          <p className="mt-2 text-[12px] leading-relaxed text-ink-secondary">
            {graphError instanceof Error
              ? graphError.message
              : '无法加载该主题图谱，请确认板块存在或后端服务已启动。'}
          </p>
          <button
            type="button"
            onClick={() => navigateToTheme(null)}
            className="mt-4 inline-flex items-center gap-1.5 rounded-lg bg-[#0F172A] px-3.5 py-2 text-[12px] font-semibold text-white hover:bg-slate-800"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            返回板块工作台
          </button>
        </div>
      </div>
    );
  }

  const themeMarketSyncTime = graph.theme.last_market_sync_at;
  const themeFinancialSyncTime = graph.theme.last_financial_sync_at ?? null;
  const topoFreshness = resolveTopologyFreshness(graph.theme);
  const activeTask = fullSyncTask ?? financialsTask ?? marketTask;
  const isPreviewingTopo = previewTopologyMutation.isPending;
  const followUpSyncSummary = describeFollowUpSync(pendingFullChain?.options);

  return (
    <div className="flex h-full w-full flex-col overflow-hidden bg-canvas">
      <TopToolbar
        theme={graph.theme}
        themes={themes}
        nodes={graph.nodes}
        filter={filter}
        isSyncingMarket={isSyncingMarket}
        isSyncingFinancials={isSyncingFinancials}
        isSyncingFull={isSyncingFull}
        isRefreshingTopology={isPreviewingTopo}
        onBackToHub={() => navigateToTheme(null)}
        onSwitchTheme={(slug) => navigateToTheme(slug)}
        onFilterChange={setFilter}
        onSelectNode={handleSelectEntity}
        onResetView={handleResetView}
        onOpenAddEntity={() => setShowAddModal(true)}
        onSyncMarket={handleSyncAllMarket}
        onSyncFinancials={handleSyncAllFinancials}
        onConfirmFullChainRefresh={handleConfirmFullChainRefresh}
        onOpenBulkImport={() => setShowBulkImport(true)}
        onOpenComps={() => setCompsModal({ open: true, subSegment: null })}
        onOpenDiagnostics={() => setShowDiagnostics(true)}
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
            heatmapMode={heatmapMode}
            resetSignal={resetSignal}
            onHeatmapModeChange={setHeatmapMode}
            onOpenComps={(seg) => setCompsModal({ open: true, subSegment: seg ?? null })}
            onToggleSegment={handleToggleSegment}
            onSelectEntity={handleSelectEntity}
          />
        </ReactFlowProvider>

        {toastNode}

        {/* Bottom-right 3-track freshness status plaque / SSE progress pill */}
        <div
          data-testid="sync-status-pill"
          style={{
            right: effectiveSelectedId !== null ? 456 : 16,
            transition: 'right 220ms cubic-bezier(0.22, 1, 0.36, 1)',
          }}
          title={[
            activeTask ? activeTask.message : null,
            ...topoFreshness.tooltipLines,
            themeMarketSyncTime
              ? `本板块行情最近更新：${formatSyncTimestamp(themeMarketSyncTime)}`
              : '本板块尚未同步实盘行情',
            themeFinancialSyncTime
              ? `本板块财报最近更新：${formatSyncTimestamp(themeFinancialSyncTime)}`
              : '本板块尚未同步定期财报',
          ]
            .filter(Boolean)
            .join('\n')}
          className={[
            'fixed bottom-4 z-20 flex items-center gap-2 rounded-full border px-3 py-1.5 text-[11px] shadow-sm backdrop-blur-sm',
            activeTask || isPreviewingTopo
              ? 'border-blue-200/95 bg-blue-50/95 text-blue-800'
              : hasSyncAlert
                ? 'border-red-200/90 bg-red-50/95 text-red-700'
                : 'border-slate-200/90 bg-white/95 text-ink-secondary',
          ].join(' ')}
        >
          {isPreviewingTopo ? (
            <>
              <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-indigo-600" />
              <span className="font-medium text-indigo-900">
                正在拉取最新产业链成分进行只读增量比对...
              </span>
            </>
          ) : activeTask ? (
            <>
              <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-blue-600" />
              <span className="tabular-nums max-w-[240px] truncate font-medium">
                {formatTaskProgressLabel(activeTask)}
              </span>
              <div className="h-1.5 w-16 overflow-hidden rounded-full bg-blue-200/80">
                <div
                  className="h-full rounded-full bg-blue-600 transition-all duration-300"
                  style={{ width: `${computeTaskPercent(activeTask)}%` }}
                />
              </div>
            </>
          ) : (
            <div className="tabular-nums flex items-center gap-2">
              <span
                data-testid="canvas-topo-time"
                data-topo-freshness={topoFreshness.mode}
                className="inline-flex items-center gap-1"
              >
                {topoFreshness.isVerifiedLatest ? (
                  <CheckCircle2 className="h-3 w-3 shrink-0 text-emerald-600" />
                ) : (
                  <GitBranch className="h-3 w-3 shrink-0 text-indigo-600" />
                )}
                <span className={topoFreshness.isVerifiedLatest ? 'font-medium text-emerald-700' : 'text-ink-muted'}>
                  {topoFreshness.plaqueLabel}
                </span>
                <span className="font-semibold text-ink-primary">{topoFreshness.timeText}</span>
              </span>
              <span className="h-3 w-px bg-slate-200" />
              <span data-testid="canvas-market-time" className="inline-flex items-center gap-1">
                {hasSyncAlert ? (
                  <AlertTriangle className="h-3 w-3 shrink-0 text-red-500" />
                ) : (
                  <Radio
                    className={`h-3 w-3 shrink-0 ${
                      themeMarketSyncTime ? 'text-emerald-500' : 'text-slate-300'
                    }`}
                  />
                )}
                {themeMarketSyncTime ? (
                  <>
                    <span className="text-ink-muted">行情</span>
                    <span className="font-medium text-ink-secondary">
                      {formatSyncTimestamp(themeMarketSyncTime)}
                    </span>
                  </>
                ) : (
                  <span className="text-ink-muted">行情待同步</span>
                )}
              </span>
              {themeFinancialSyncTime && (
                <span data-testid="canvas-financial-time" className="hidden items-center gap-2 xl:inline-flex">
                  <span className="h-3 w-px bg-slate-200" />
                  <span>
                    <span className="text-ink-muted">财报 </span>
                    {formatSyncTimestamp(themeFinancialSyncTime)}
                  </span>
                </span>
              )}
            </div>
          )}
        </div>

        {effectiveSelectedId !== null && (
          <StockDetailDrawer
            themeSlug={graph.theme.slug}
            themeName={graph.theme.name}
            layers={graph.layers}
            entityId={effectiveSelectedId}
            corePaths={highlight.corePaths}
            nodeMap={nodeMap}
            isSyncingMarket={isSyncingMarket}
            isSyncingFinancials={isSyncingFinancials}
            onSyncStockMarket={handleSyncStockMarket}
            onSyncStockFinancials={handleSyncStockFinancials}
            onNotify={handleNotify}
            onEntityDeleted={() => setSelectedEntityId(null)}
            onSwitchTheme={(slug) => navigateToTheme(slug)}
            onClose={() => setSelectedEntityId(null)}
            onSelectEntity={handleSelectEntity}
          />
        )}

        {showAddModal && (
          <AddEntityModal
            themeSlug={graph.theme.slug}
            themeName={graph.theme.name}
            layers={graph.layers}
            coreEntityId={graph.theme.core_entity_id}
            nodes={graph.nodes}
            onClose={() => setShowAddModal(false)}
            onCreated={handleEntityCreated}
          />
        )}

        {showBulkImport && (
          <BulkImportModal
            themeSlug={graph.theme.slug}
            themeName={graph.theme.name}
            layers={graph.layers}
            nodes={graph.nodes}
            onClose={() => setShowBulkImport(false)}
            onImported={handleBulkImported}
          />
        )}

        {compsModal.open && (
          <SegmentCompsModal
            themeSlug={graph.theme.slug}
            themeName={graph.theme.name}
            initialSubSegment={compsModal.subSegment}
            onClose={() => setCompsModal({ open: false, subSegment: null })}
            onSelectEntity={handleSelectEntity}
            onNotify={handleNotify}
          />
        )}

        {showDiagnostics && <DiagnosticsModal onClose={() => setShowDiagnostics(false)} />}

        {topologyPreview && (
          <TopologyRefreshModal
            themeSlug={pendingFullChain?.themeSlug ?? graph.theme.slug}
            themeName={pendingFullChain?.themeName ?? graph.theme.name}
            layers={graph.layers}
            preview={topologyPreview}
            followUpSyncSummary={followUpSyncSummary}
            onSkipTopologyAndSync={followUpSyncSummary ? handleSkipTopologyAndSync : null}
            onClose={() => {
              pendingFullChainRef.current = null;
              setPendingFullChain(null);
              setTopologyPreview(null);
            }}
            onCommitted={handleTopologyCommitted}
            onNotify={handleNotify}
          />
        )}
      </main>
    </div>
  );
}

export default App;
