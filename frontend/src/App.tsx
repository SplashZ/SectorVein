import { useCallback, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ReactFlowProvider } from '@xyflow/react';
import { AlertCircle, Radio } from 'lucide-react';
import { fetchSyncStatus, fetchThemeGraph } from './api/client';
import { M1PreviewDrawer } from './components/drawer/M1PreviewDrawer';
import { SupplyChainCanvas } from './components/graph/SupplyChainCanvas';
import { TopToolbar } from './components/layout/TopToolbar';
import type { GraphNodeData, QuickFilter } from './types/graph';
import { computeHighlightState, filterGraph } from './utils/graphTraversal';

const DEFAULT_THEME_SLUG = 'huawei-ascend';

export function App() {
  const [selectedEntityId, setSelectedEntityId] = useState<number | null>(null);
  const [filter, setFilter] = useState<QuickFilter>('ALL');
  const [resetSignal, setResetSignal] = useState(0);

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

  const handleResetView = useCallback(() => {
    setSelectedEntityId(null);
    setResetSignal((n) => n + 1);
  }, []);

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
        nodes={filtered.nodes}
        filter={filter}
        onFilterChange={setFilter}
        onSelectNode={setSelectedEntityId}
        onResetView={handleResetView}
      />

      <main className="relative flex-1 overflow-hidden">
        <ReactFlowProvider>
          <SupplyChainCanvas
            layers={graph.layers}
            nodes={filtered.nodes}
            edges={filtered.edges}
            selectedEntityId={effectiveSelectedId}
            highlight={highlight}
            resetSignal={resetSignal}
            onSelectEntity={setSelectedEntityId}
          />
        </ReactFlowProvider>

        {/* Bottom-right subtle status badge (moves left when drawer opens) */}
        <div
          style={{
            right: effectiveSelectedId !== null ? 456 : 16,
            transition: 'right 220ms cubic-bezier(0.22, 1, 0.36, 1)',
          }}
          className="pointer-events-none fixed bottom-4 z-20 flex items-center gap-2 rounded-full border border-slate-200/90 bg-white/92 px-3 py-1.5 text-[11px] text-ink-secondary shadow-sm backdrop-blur-sm"
        >
          <Radio className="h-3 w-3 text-emerald-500" />
          <span>
            {syncStatus?.market?.finished_at
              ? `行情同步于 ${syncStatus.market.finished_at.slice(0, 16)}`
              : 'M1 视觉样板 · 点击标的穿透昇腾链路'}
          </span>
        </div>

        {effectiveSelectedId !== null && (
          <M1PreviewDrawer
            themeSlug={graph.theme.slug}
            entityId={effectiveSelectedId}
            corePaths={highlight.corePaths}
            nodeMap={nodeMap}
            onClose={() => setSelectedEntityId(null)}
            onSelectEntity={setSelectedEntityId}
          />
        )}
      </main>
    </div>
  );
}

export default App;
