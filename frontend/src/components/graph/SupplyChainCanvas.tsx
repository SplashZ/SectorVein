import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Background,
  BackgroundVariant,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlow,
  useReactFlow,
  useStore,
  type Edge,
  type Node,
} from '@xyflow/react';
import { BarChart3, Compass, Flame, Map as MapIcon } from 'lucide-react';
import type { GraphEdgeData, GraphNodeData, HeatmapMode, ThemeLayer } from '../../types/graph';
import { HEATMAP_MODES } from '../../utils/heatmapColors';
import {
  computeSmartEdgeRoute,
  resolveEdgeLabelCollisions,
  type LabelAnchorInput,
} from '../../utils/edgeRouting';
import { CARD_WIDTH, computeWidescreenBandLayout } from '../../utils/graphLayout';
import { computeHighlightState, type HighlightResult } from '../../utils/graphTraversal';
import { ZOOM_LOD_PRESETS, getZoomLod, type ZoomLod } from '../../utils/zoomLod';
import { BandBackdropNode, SegmentBackdropNode } from './BackdropNodes';
import { CoreAnchorNode, RelayEntityNode, StockEntityNode } from './EntityNodes';
import { SupplyChainEdge, type SupplyChainEdgeData } from './SupplyChainEdge';

const NODE_TYPES = {
  bandBackdrop: BandBackdropNode,
  segmentBackdrop: SegmentBackdropNode,
  coreAnchor: CoreAnchorNode,
  stockEntity: StockEntityNode,
  relayEntity: RelayEntityNode,
};

const EDGE_TYPES = {
  supplyChain: SupplyChainEdge,
};

const DRAWER_WIDTH = 440;
const LOD_ORDER: ZoomLod[] = ['macro', 'standard', 'detail'];

function MapLodControlBar({
  onSelectLod,
}: {
  onSelectLod: (lod: ZoomLod) => void;
}) {
  const zoom = useStore((s) => s.transform[2]);
  const activeLod = getZoomLod(zoom);
  const pct = Math.round(zoom * 100);

  return (
    <div
      data-testid="zoom-lod-bar"
      data-active-lod={activeLod}
      className="flex items-center gap-1 rounded-lg border border-slate-200/95 bg-white/95 p-0.5 shadow-sm backdrop-blur-sm"
    >
      <span className="inline-flex items-center gap-1 pl-2 pr-1 text-[10px] font-medium text-slate-400">
        <Compass className="h-3 w-3 text-blue-500" />
        视角
      </span>
      {LOD_ORDER.map((lod) => {
        const preset = ZOOM_LOD_PRESETS[lod];
        const active = activeLod === lod;
        return (
          <button
            key={lod}
            type="button"
            title={preset.hint}
            data-lod-btn={lod}
            onClick={() => onSelectLod(lod)}
            className={[
              'rounded-md px-2 py-1 text-[11px] font-medium transition',
              active
                ? 'bg-[#0F172A] text-white shadow-xs'
                : 'text-ink-secondary hover:bg-slate-100 hover:text-ink-primary',
            ].join(' ')}
          >
            {preset.label}
          </button>
        );
      })}
      <span className="tabular-nums border-l border-slate-200/80 pl-2 pr-2 text-[10px] font-semibold text-ink-muted">
        {pct}%
      </span>
    </div>
  );
}

interface SupplyChainCanvasProps {
  layers: ThemeLayer[];
  nodes: GraphNodeData[];
  edges: GraphEdgeData[];
  selectedEntityId: number | null;
  highlight: HighlightResult;
  expandedSegments: Set<string>;
  heatmapMode: HeatmapMode;
  resetSignal: number;
  onHeatmapModeChange: (mode: HeatmapMode) => void;
  onOpenComps: (subSegment?: string | null) => void;
  onToggleSegment: (segmentKey: string) => void;
  onSelectEntity: (entityId: number | null) => void;
}

export function SupplyChainCanvas({
  layers,
  nodes,
  edges,
  selectedEntityId,
  highlight,
  expandedSegments,
  heatmapMode,
  resetSignal,
  onHeatmapModeChange,
  onOpenComps,
  onToggleSegment,
  onSelectEntity,
}: SupplyChainCanvasProps) {
  const { fitView, setViewport, getViewport } = useReactFlow();
  const containerRef = useRef<HTMLDivElement>(null);
  const hoverClearTimerRef = useRef<number | null>(null);
  const [showMiniMap, setShowMiniMap] = useState(false);
  const [hoveredEntityId, setHoveredEntityId] = useState<number | null>(null);

  useEffect(() => {
    if (selectedEntityId !== null) {
      if (hoverClearTimerRef.current !== null) {
        window.clearTimeout(hoverClearTimerRef.current);
        hoverClearTimerRef.current = null;
      }
      setHoveredEntityId(null);
    }
  }, [selectedEntityId]);

  useEffect(() => {
    return () => {
      if (hoverClearTimerRef.current !== null) {
        window.clearTimeout(hoverClearTimerRef.current);
      }
    };
  }, []);

  const layout = useMemo(
    () => computeWidescreenBandLayout(layers, nodes, expandedSegments),
    [layers, nodes, expandedSegments],
  );

  const coreAnchorId = useMemo(
    () => nodes.find((n) => n.entity_type === 'CORE_ANCHOR')?.entity_id ?? null,
    [nodes],
  );

  const hoverHighlight = useMemo(
    () =>
      selectedEntityId === null && hoveredEntityId !== null
        ? computeHighlightState(hoveredEntityId, nodes, edges, coreAnchorId)
        : null,
    [selectedEntityId, hoveredEntityId, nodes, edges, coreAnchorId],
  );

  const hasSelection = selectedEntityId !== null;
  const hasHover = !hasSelection && hoveredEntityId !== null;
  const activeHighlight = hasSelection ? highlight : hoverHighlight ?? highlight;

  // Click any segment header to fly smoothly into Detail LOD (1.22x) centered on that segment
  const handleFocusSegment = useCallback(
    (segmentKey: string) => {
      const container = containerRef.current;
      const seg = layout.segments.find((s) => s.segmentKey === segmentKey);
      if (!container || !seg) return;

      const rect = container.getBoundingClientRect();
      const viewW = Math.min(rect.width, window.innerWidth);
      const viewH = Math.min(rect.height, window.innerHeight - 56);
      const usableW = selectedEntityId !== null ? Math.max(viewW - DRAWER_WIDTH, 360) : viewW;

      const targetZoom = ZOOM_LOD_PRESETS.detail.zoom;
      const segCenterX = seg.x + seg.width / 2;
      const segCenterY = seg.y + seg.height / 2;

      setViewport(
        {
          x: usableW / 2 - segCenterX * targetZoom,
          y: viewH / 2 - segCenterY * targetZoom,
          zoom: targetZoom,
        },
        { duration: 420 },
      );
    },
    [layout.segments, selectedEntityId, setViewport],
  );

  // One-click 3-tier map LOD switcher (全景 / 标准 / 细节)
  const handleSelectLod = useCallback(
    (targetLod: ZoomLod) => {
      const container = containerRef.current;
      if (!container) return;

      const rect = container.getBoundingClientRect();
      const viewW = Math.min(rect.width, window.innerWidth);
      const viewH = Math.min(rect.height, window.innerHeight - 56);
      const usableW = selectedEntityId !== null ? Math.max(viewW - DRAWER_WIDTH, 360) : viewW;

      if (targetLod === 'standard' && selectedEntityId === null) {
        fitView({ padding: 0.06, duration: 380, minZoom: 0.58, maxZoom: 0.96 });
        return;
      }

      const targetZoom = ZOOM_LOD_PRESETS[targetLod].zoom;

      // Compute graph bounds for macro centering, or current viewport center for detail zoom-in
      if (targetLod === 'macro') {
        let minX = Infinity;
        let minY = Infinity;
        let maxX = -Infinity;
        let maxY = -Infinity;
        for (const b of layout.bands) {
          minX = Math.min(minX, b.x);
          minY = Math.min(minY, b.y);
          maxX = Math.max(maxX, b.x + b.width);
          maxY = Math.max(maxY, b.y + b.height);
        }
        if (Number.isFinite(minX)) {
          const cx = (minX + maxX) / 2;
          const cy = (minY + maxY) / 2;
          setViewport(
            {
              x: usableW / 2 - cx * targetZoom,
              y: viewH / 2 - cy * targetZoom,
              zoom: targetZoom,
            },
            { duration: 400 },
          );
          return;
        }
      }

      // Focus selected entity if any, otherwise zoom smoothly around current viewport center
      if (selectedEntityId !== null) {
        const pos = layout.positions.get(selectedEntityId);
        if (pos) {
          const cx = pos.x + pos.width / 2;
          const cy = pos.y + pos.height / 2;
          setViewport(
            {
              x: usableW / 2 - cx * targetZoom,
              y: viewH / 2 - cy * targetZoom,
              zoom: targetZoom,
            },
            { duration: 380 },
          );
          return;
        }
      }

      const curr = getViewport();
      const worldCenterX = (usableW / 2 - curr.x) / curr.zoom;
      const worldCenterY = (viewH / 2 - curr.y) / curr.zoom;
      setViewport(
        {
          x: usableW / 2 - worldCenterX * targetZoom,
          y: viewH / 2 - worldCenterY * targetZoom,
          zoom: targetZoom,
        },
        { duration: 380 },
      );
    },
    [fitView, getViewport, layout.bands, layout.positions, selectedEntityId, setViewport],
  );

  const rfNodes = useMemo<Node[]>(() => {
    const backdropBands: Node[] = layout.bands.map((band) => ({
      id: band.id,
      type: 'bandBackdrop',
      position: { x: band.x, y: band.y },
      initialWidth: band.width,
      initialHeight: band.height,
      data: {
        layerCode: band.layerCode,
        title: band.title,
        count: band.count,
        coreCount: band.coreCount,
        width: band.width,
        height: band.height,
      },
      draggable: false,
      selectable: false,
      connectable: false,
      zIndex: -20,
    }));

    const backdropSegments: Node[] = layout.segments.map((seg) => ({
      id: seg.id,
      type: 'segmentBackdrop',
      position: { x: seg.x, y: seg.y },
      initialWidth: seg.width,
      initialHeight: seg.height,
      data: {
        segmentKey: seg.segmentKey,
        layerCode: seg.layerCode,
        title: seg.title,
        totalCount: seg.totalCount,
        visibleCount: seg.visibleCount,
        hiddenCount: seg.hiddenCount,
        isExpanded: seg.isExpanded,
        width: seg.width,
        height: seg.height,
        onToggleExpand: onToggleSegment,
        onFocusSegment: handleFocusSegment,
        onCompareSegment: (segTitle: string) => onOpenComps(segTitle),
      },
      draggable: false,
      selectable: false,
      connectable: false,
      zIndex: -10,
    }));

    const entityNodes: Node[] = nodes
      .filter((entity) => layout.visibleEntityIds.has(entity.entity_id))
      .map((entity) => {
        const pos = layout.positions.get(entity.entity_id) ?? {
          entityId: entity.entity_id,
          layerCode: entity.layer_code,
          x: 0,
          y: 0,
          width: CARD_WIDTH,
          height: 114,
        };
        const isSelected = selectedEntityId === entity.entity_id;
        const isHighlighted = activeHighlight.highlightedNodeIds.has(entity.entity_id);
        // Never dim all other 30+ cards on transient hover (causes full-screen strobe flicker!);
        // dim unrelated cards ONLY when a node is explicitly clicked/selected.
        const isDimmed = hasSelection && !isHighlighted;

        const nodeType =
          entity.entity_type === 'CORE_ANCHOR'
            ? 'coreAnchor'
            : entity.entity_type === 'UNLISTED'
              ? 'relayEntity'
              : 'stockEntity';

        return {
          id: `entity-${entity.entity_id}`,
          type: nodeType,
          position: { x: pos.x, y: pos.y },
          initialWidth: pos.width,
          initialHeight: pos.height,
          data: {
            entity,
            isSelected,
            isHighlighted,
            isDimmed,
            heatmapMode,
          },
          draggable: false,
          selectable: true,
          connectable: false,
          zIndex: isSelected ? 35 : isHighlighted ? 30 : 10,
        };
      });

    return [...backdropBands, ...backdropSegments, ...entityNodes];
  }, [
    layout,
    nodes,
    selectedEntityId,
    activeHighlight,
    hasSelection,
    heatmapMode,
    onToggleSegment,
    handleFocusSegment,
    onOpenComps,
  ]);

  const rfEdges = useMemo<Edge<SupplyChainEdgeData>[]>(() => {
    const visibleEdges = edges.filter(
      (edge) =>
        layout.visibleEntityIds.has(edge.source_entity_id) &&
        layout.visibleEntityIds.has(edge.target_entity_id),
    );

    const pairIndices = new Map<number, { idx: number; total: number }>();
    const pairGroups = new Map<string, number[]>();

    for (const edge of visibleEdges) {
      const a = Math.min(edge.source_entity_id, edge.target_entity_id);
      const b = Math.max(edge.source_entity_id, edge.target_entity_id);
      const key = `${a}-${b}`;
      const list = pairGroups.get(key) ?? [];
      list.push(edge.id);
      pairGroups.set(key, list);
    }

    for (const [, ids] of pairGroups.entries()) {
      ids.forEach((eid, idx) => {
        pairIndices.set(eid, { idx, total: ids.length });
      });
    }

    // Group highlighted edges sharing a corridor so only active edges fan out cleanly;
    // idle edges bundle neatly onto shared subway-style vertical gutters & horizontal trunks.
    const highlightedLaneGroups = new Map<string, number[]>();
    for (const edge of visibleEdges) {
      if (!activeHighlight.highlightedEdgeIds.has(edge.id)) continue;
      const sPos = layout.positions.get(edge.source_entity_id);
      const tPos = layout.positions.get(edge.target_entity_id);
      const laneKey = `${sPos?.layerCode ?? 'u'}->${tPos?.layerCode ?? 'm'}::${Math.round((sPos?.x ?? 0) / 280)}`;
      const bucket = highlightedLaneGroups.get(laneKey) ?? [];
      bucket.push(edge.id);
      highlightedLaneGroups.set(laneKey, bucket);
    }
    const laneMetaByEdge = new Map<number, { idx: number; total: number }>();
    for (const ids of highlightedLaneGroups.values()) {
      ids.forEach((eid, idx) => {
        laneMetaByEdge.set(eid, { idx, total: ids.length });
      });
    }

    const allowLabels = activeHighlight.highlightedEdgeIds.size <= 10;

    // Pass 1: compute obstacle-free route for every visible edge
    const routedItems = visibleEdges.map((edge) => {
      const srcPos = layout.positions.get(edge.source_entity_id);
      const tgtPos = layout.positions.get(edge.target_entity_id);
      const isHighlighted = activeHighlight.highlightedEdgeIds.has(edge.id);
      const laneMeta = laneMetaByEdge.get(edge.id) ?? { idx: 0, total: 1 };

      const smartRoute =
        srcPos && tgtPos
          ? computeSmartEdgeRoute({
              srcPos,
              tgtPos,
              positions: layout.positions,
              segments: layout.segments,
              bands: layout.bands,
              laneIndex: laneMeta.idx,
              laneCount: laneMeta.total,
              isHighlighted,
            })
          : {
              sourceHandle: 'bottom-out' as const,
              targetHandle: 'top-in' as const,
              waypoints: [],
              labelPoint: null,
              mode: 'direct-bezier' as const,
            };

      const defaultLabelPoint =
        smartRoute.labelPoint ??
        (srcPos && tgtPos
          ? {
              x: (srcPos.x + srcPos.width / 2 + tgtPos.x + tgtPos.width / 2) / 2,
              y: (srcPos.y + srcPos.height / 2 + tgtPos.y + tgtPos.height / 2) / 2,
            }
          : null);

      return { edge, isHighlighted, smartRoute, defaultLabelPoint };
    });

    // Pass 2: resolve any label collisions among currently highlighted edges
    const activeLabelInputs: LabelAnchorInput[] = [];
    if (allowLabels) {
      for (const item of routedItems) {
        if (item.isHighlighted && item.edge.edge_label && item.defaultLabelPoint) {
          activeLabelInputs.push({
            id: item.edge.id,
            x: item.defaultLabelPoint.x,
            y: item.defaultLabelPoint.y,
            text: item.edge.edge_label,
          });
        }
      }
    }
    const resolvedLabels = resolveEdgeLabelCollisions(activeLabelInputs);

    return routedItems.map(({ edge, isHighlighted, smartRoute, defaultLabelPoint }) => {
      const isDimmed = hasSelection && !isHighlighted;
      const isHoverSoftened = hasHover && !isHighlighted;

      const groupMeta = pairIndices.get(edge.id);
      let curveOffset = 0;
      if (isHighlighted && groupMeta && groupMeta.total > 1) {
        curveOffset = (groupMeta.idx - (groupMeta.total - 1) / 2) * 24;
      }

      const showArrow = isHighlighted || (!hasSelection && edge.strength === 'CORE');
      const markerColor = isHighlighted
        ? edge.relation_type === 'EQUITY'
          ? '#D97706'
          : edge.relation_type === 'INDIRECT_SUPPLY'
            ? '#0284C7'
            : edge.relation_type === 'ECOSYSTEM'
              ? '#0D9488'
              : '#2563EB'
        : isHoverSoftened
          ? '#94A3B8'
          : '#64748B';

      return {
        id: `edge-${edge.id}`,
        source: `entity-${edge.source_entity_id}`,
        target: `entity-${edge.target_entity_id}`,
        sourceHandle: smartRoute.sourceHandle,
        targetHandle: smartRoute.targetHandle,
        type: 'supplyChain',
        // Highlighted paths rise cleanly above all cards (zIndex 40);
        // all visible idle corridor edges stay cleanly above segment borders at zIndex 14.
        zIndex: isHighlighted ? 40 : isDimmed ? 3 : 14,
        markerEnd: showArrow
          ? {
              type: MarkerType.ArrowClosed,
              width: isHighlighted ? 15 : 13,
              height: isHighlighted ? 15 : 13,
              color: markerColor,
            }
          : undefined,
        data: {
          relationType: edge.relation_type,
          edgeLabel: edge.edge_label,
          strength: edge.strength,
          isHighlighted,
          isDimmed,
          isHoverSoftened,
          allowLabel: allowLabels,
          curveOffset,
          waypoints: smartRoute.waypoints,
          labelPoint: resolvedLabels.get(edge.id) ?? defaultLabelPoint,
        },
      };
    });
  }, [edges, layout, activeHighlight, hasSelection, hasHover]);

  // Fit full 3-band widescreen poster on initial load or explicit reset
  useEffect(() => {
    if (selectedEntityId !== null) return;
    const timer = setTimeout(() => {
      fitView({ padding: 0.06, duration: 340, maxZoom: 0.96 });
    }, 60);
    return () => clearTimeout(timer);
  }, [fitView, resetSignal, nodes.length, expandedSegments.size, selectedEntityId]);

  // Frame entire highlighted penetration path cleanly in left viewport next to 440px drawer
  useEffect(() => {
    if (selectedEntityId === null) return;
    const container = containerRef.current;
    if (!container) return;

    const frameSelection = (duration: number) => {
      const targetIds =
        highlight.highlightedNodeIds.size > 0
          ? Array.from(highlight.highlightedNodeIds)
          : [selectedEntityId];

      let minX = Infinity;
      let minY = Infinity;
      let maxX = -Infinity;
      let maxY = -Infinity;

      for (const id of targetIds) {
        const pos = layout.positions.get(id);
        if (!pos) continue;
        minX = Math.min(minX, pos.x);
        minY = Math.min(minY, pos.y);
        maxX = Math.max(maxX, pos.x + pos.width);
        maxY = Math.max(maxY, pos.y + pos.height);
      }

      if (!Number.isFinite(minX)) return;

      const rect = container.getBoundingClientRect();
      const viewW = Math.min(rect.width, window.innerWidth);
      const viewH = Math.min(rect.height, window.innerHeight - 56);
      const availW = Math.max(viewW - DRAWER_WIDTH - 112, 320);
      const availH = Math.max(viewH - 96, 300);
      const boxW = Math.max(maxX - minX, 240);
      const boxH = Math.max(maxY - minY, 120);

      const zoom = Math.min(Math.max(Math.min(availW / boxW, availH / boxH), 0.52), 0.98);
      const boxCenterX = (minX + maxX) / 2;
      const boxCenterY = (minY + maxY) / 2;

      const targetScreenCenterX = (viewW - DRAWER_WIDTH) / 2;
      const targetScreenCenterY = viewH / 2;

      const vpX = targetScreenCenterX - boxCenterX * zoom;
      const vpY = targetScreenCenterY - boxCenterY * zoom;

      setViewport({ x: vpX, y: vpY, zoom }, { duration });
    };

    frameSelection(360);

    const initialRect = container.getBoundingClientRect();
    let lastW = Math.round(initialRect.width);
    let lastH = Math.round(initialRect.height);

    let rafId: number | null = null;
    const observer = new ResizeObserver((entries) => {
      const entry = entries[0];
      if (!entry) return;
      const nextW = Math.round(entry.contentRect.width);
      const nextH = Math.round(entry.contentRect.height);
      if (nextW === lastW && nextH === lastH) return;
      lastW = nextW;
      lastH = nextH;
      if (rafId !== null) window.cancelAnimationFrame(rafId);
      rafId = window.requestAnimationFrame(() => {
        rafId = null;
        frameSelection(0);
      });
    });
    observer.observe(container);
    return () => {
      if (rafId !== null) window.cancelAnimationFrame(rafId);
      observer.disconnect();
    };
  }, [selectedEntityId, highlight.highlightedNodeIds, layout, setViewport]);

  const handleNodeClick = useCallback(
    (_event: React.MouseEvent, node: Node) => {
      if (!node.id.startsWith('entity-')) return;
      const eid = Number(node.id.replace('entity-', ''));
      if (!Number.isNaN(eid)) {
        setHoveredEntityId(null);
        onSelectEntity(eid);
      }
    },
    [onSelectEntity],
  );

  const handleNodeMouseEnter = useCallback(
    (_event: React.MouseEvent, node: Node) => {
      if (selectedEntityId !== null || !node.id.startsWith('entity-')) return;
      if (hoverClearTimerRef.current !== null) {
        window.clearTimeout(hoverClearTimerRef.current);
        hoverClearTimerRef.current = null;
      }
      const eid = Number(node.id.replace('entity-', ''));
      if (!Number.isNaN(eid) && eid !== coreAnchorId) {
        setHoveredEntityId((prev) => (prev === eid ? prev : eid));
      }
    },
    [selectedEntityId, coreAnchorId],
  );

  const handleNodeMouseLeave = useCallback(
    (_event: React.MouseEvent, node: Node) => {
      if (selectedEntityId !== null || !node.id.startsWith('entity-')) return;
      if (hoverClearTimerRef.current !== null) {
        window.clearTimeout(hoverClearTimerRef.current);
      }
      hoverClearTimerRef.current = window.setTimeout(() => {
        setHoveredEntityId(null);
        hoverClearTimerRef.current = null;
      }, 90);
    },
    [selectedEntityId],
  );

  return (
    <div ref={containerRef} className="relative h-full w-full bg-canvas">
      <ReactFlow
        nodes={rfNodes}
        edges={rfEdges}
        nodeTypes={NODE_TYPES}
        edgeTypes={EDGE_TYPES}
        onNodeClick={handleNodeClick}
        onNodeMouseEnter={handleNodeMouseEnter}
        onNodeMouseLeave={handleNodeMouseLeave}
        onPaneClick={() => {
          setHoveredEntityId(null);
          onSelectEntity(null);
        }}
        minZoom={0.42}
        maxZoom={1.75}
        fitView
        fitViewOptions={{ padding: 0.06, maxZoom: 0.96 }}
        proOptions={{ hideAttribution: true }}
        nodesDraggable={false}
        nodesConnectable={false}
        elementsSelectable
      >
        <Background variant={BackgroundVariant.Dots} gap={20} size={1.25} color="#CBD5E1" />
        <Controls position="bottom-left" showInteractive={false} />
        {showMiniMap && (
          <MiniMap
            position="bottom-left"
            style={{ marginLeft: 52, marginBottom: 46, width: 168, height: 112 }}
            pannable
            zoomable
            nodeColor={(node) => {
              if (node.type === 'coreAnchor') return '#0F172A';
              if (node.type === 'stockEntity') return '#2563EB';
              if (node.type === 'relayEntity') return '#64748B';
              return 'rgba(226, 232, 240, 0.35)';
            }}
            maskColor="rgba(248, 250, 252, 0.72)"
          />
        )}

        {/* Top-left floating Heatmap Coloring Switcher + Quick Segment Comps trigger */}
        <div
          data-testid="heatmap-mode-bar"
          className="absolute left-4 top-3 z-20 flex flex-wrap items-center gap-1.5"
        >
          <div className="flex items-center gap-0.5 rounded-lg border border-slate-200/95 bg-white/95 p-0.5 shadow-sm backdrop-blur-sm">
            <span className="inline-flex items-center gap-1 pl-2 pr-1 text-[10.5px] font-medium text-slate-400">
              <Flame className="h-3 w-3 text-amber-500" />
              热力
            </span>
            {HEATMAP_MODES.map((m) => {
              const active = heatmapMode === m.mode;
              return (
                <button
                  key={m.mode}
                  type="button"
                  data-testid={`heatmap-btn-${m.mode}`}
                  onClick={() => onHeatmapModeChange(m.mode)}
                  className={[
                    'rounded-md px-2 py-1 text-[11px] font-medium transition',
                    active
                      ? 'bg-[#0F172A] text-white shadow-xs'
                      : 'text-ink-secondary hover:bg-slate-100 hover:text-ink-primary',
                  ].join(' ')}
                >
                  {m.shortLabel}
                </button>
              );
            })}
          </div>

          <button
            type="button"
            data-testid="canvas-open-comps-btn"
            onClick={() => onOpenComps(null)}
            className="inline-flex h-[30px] items-center gap-1.5 rounded-lg border border-slate-200/95 bg-white/95 px-2.5 text-[11px] font-semibold text-ink-primary shadow-sm backdrop-blur-sm transition hover:border-blue-300 hover:bg-blue-50/70 hover:text-blue-700"
          >
            <BarChart3 className="h-3.5 w-3.5 text-blue-600" />
            横向对比
          </button>
        </div>

        {/* Bottom-left Map Controls: MiniMap toggle + 3-tier Semantic Zoom LOD bar + Heatmap Legend */}
        <div className="absolute bottom-[15px] left-[52px] z-20 flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setShowMiniMap((v) => !v)}
            title={showMiniMap ? '隐藏小地图' : '显示小地图'}
            className={[
              'inline-flex h-[32px] items-center gap-1.5 rounded-lg border px-2.5 text-[11px] font-medium shadow-sm backdrop-blur-sm transition',
              showMiniMap
                ? 'border-blue-300 bg-blue-50/95 text-blue-700'
                : 'border-slate-200 bg-white/95 text-ink-secondary hover:border-slate-300 hover:text-ink-primary',
            ].join(' ')}
          >
            <MapIcon className="h-3.5 w-3.5" />
            小地图
          </button>

          <MapLodControlBar onSelectLod={handleSelectLod} />

          {heatmapMode !== 'STANDARD' && (
            <div
              data-testid="heatmap-legend-bar"
              className="flex items-center gap-2 rounded-lg border border-slate-200/95 bg-white/95 px-2.5 py-1 text-[10.5px] text-ink-secondary shadow-sm backdrop-blur-sm"
            >
              {(HEATMAP_MODES.find((m) => m.mode === heatmapMode)?.legend ?? []).map((item) => (
                <span key={item.label} className="inline-flex items-center gap-1 whitespace-nowrap">
                  <span
                    style={{ backgroundColor: item.bg, borderColor: item.border }}
                    className="h-2.5 w-2.5 rounded-[3px] border"
                  />
                  <span>{item.label}</span>
                </span>
              ))}
            </div>
          )}
        </div>
      </ReactFlow>
    </div>
  );
}
