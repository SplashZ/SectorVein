import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Background,
  BackgroundVariant,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlow,
  useReactFlow,
  type Edge,
  type Node,
} from '@xyflow/react';
import { Map as MapIcon } from 'lucide-react';
import type { GraphEdgeData, GraphNodeData, ThemeLayer } from '../../types/graph';
import { computeWidescreenBandLayout } from '../../utils/graphLayout';
import type { HighlightResult } from '../../utils/graphTraversal';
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

interface SupplyChainCanvasProps {
  layers: ThemeLayer[];
  nodes: GraphNodeData[];
  edges: GraphEdgeData[];
  selectedEntityId: number | null;
  highlight: HighlightResult;
  expandedSegments: Set<string>;
  resetSignal: number;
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
  resetSignal,
  onToggleSegment,
  onSelectEntity,
}: SupplyChainCanvasProps) {
  const { fitView, setViewport } = useReactFlow();
  const containerRef = useRef<HTMLDivElement>(null);
  const [showMiniMap, setShowMiniMap] = useState(false);

  const layout = useMemo(
    () => computeWidescreenBandLayout(layers, nodes, expandedSegments),
    [layers, nodes, expandedSegments],
  );

  const hasSelection = selectedEntityId !== null;

  const rfNodes = useMemo<Node[]>(() => {
    const backdropBands: Node[] = layout.bands.map((band) => ({
      id: band.id,
      type: 'bandBackdrop',
      position: { x: band.x, y: band.y },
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
          width: 214,
          height: 88,
        };
        const isSelected = selectedEntityId === entity.entity_id;
        const isHighlighted = highlight.highlightedNodeIds.has(entity.entity_id);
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
          data: {
            entity,
            isSelected,
            isHighlighted,
            isDimmed,
          },
          draggable: false,
          selectable: true,
          connectable: false,
          zIndex: isSelected ? 30 : isHighlighted ? 20 : 10,
        };
      });

    return [...backdropBands, ...backdropSegments, ...entityNodes];
  }, [layout, nodes, selectedEntityId, highlight, hasSelection, onToggleSegment]);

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

    return visibleEdges.map((edge) => {
      const srcPos = layout.positions.get(edge.source_entity_id);
      const tgtPos = layout.positions.get(edge.target_entity_id);

      let sourceHandle = 'bottom-out';
      let targetHandle = 'top-in';

      if (srcPos && tgtPos) {
        if (srcPos.layerCode === tgtPos.layerCode) {
          // Same horizontal band: route horizontally left <-> right (or vertically if stacked in same segment)
          const sameColumn = Math.abs(srcPos.x - tgtPos.x) < 40;
          if (sameColumn) {
            sourceHandle = srcPos.y > tgtPos.y ? 'top-out' : 'bottom-out';
            targetHandle = srcPos.y > tgtPos.y ? 'bottom-in' : 'top-in';
          } else if (srcPos.x < tgtPos.x) {
            sourceHandle = 'right-out';
            targetHandle = 'left-in';
          } else {
            sourceHandle = 'left-out';
            targetHandle = 'right-in';
          }
        } else {
          // Cross-band connection: clean top-to-bottom (or bottom-to-top) vertical Bezier flow
          if (srcPos.y <= tgtPos.y) {
            sourceHandle = 'bottom-out';
            targetHandle = 'top-in';
          } else {
            sourceHandle = 'top-out';
            targetHandle = 'bottom-in';
          }
        }
      }

      const isHighlighted = highlight.highlightedEdgeIds.has(edge.id);
      const isDimmed = hasSelection && !isHighlighted;

      const groupMeta = pairIndices.get(edge.id);
      let curveOffset = 0;
      if (groupMeta && groupMeta.total > 1) {
        curveOffset = (groupMeta.idx - (groupMeta.total - 1) / 2) * 32;
      }

      const markerColor = isHighlighted
        ? edge.relation_type === 'EQUITY'
          ? '#D97706'
          : edge.relation_type === 'INDIRECT_SUPPLY'
            ? '#0284C7'
            : edge.relation_type === 'ECOSYSTEM'
              ? '#0D9488'
              : '#2563EB'
        : '#CBD5E1';

      return {
        id: `edge-${edge.id}`,
        source: `entity-${edge.source_entity_id}`,
        target: `entity-${edge.target_entity_id}`,
        sourceHandle,
        targetHandle,
        type: 'supplyChain',
        zIndex: isHighlighted ? 18 : 2,
        markerEnd: {
          type: MarkerType.ArrowClosed,
          width: 14,
          height: 14,
          color: markerColor,
        },
        data: {
          relationType: edge.relation_type,
          edgeLabel: edge.edge_label,
          isHighlighted,
          isDimmed,
          curveOffset,
        },
      };
    });
  }, [edges, layout, highlight, hasSelection]);

  // Fit full 3-band widescreen poster on initial load or explicit reset (never overwrite active selection focus)
  useEffect(() => {
    if (selectedEntityId !== null) return;
    const timer = setTimeout(() => {
      fitView({ padding: 0.06, duration: 340, maxZoom: 1.02 });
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

    const observer = new ResizeObserver(() => frameSelection(0));
    observer.observe(container);
    return () => observer.disconnect();
  }, [selectedEntityId, highlight.highlightedNodeIds, layout, setViewport]);

  const handleNodeClick = useCallback(
    (_event: React.MouseEvent, node: Node) => {
      if (!node.id.startsWith('entity-')) return;
      const eid = Number(node.id.replace('entity-', ''));
      if (!Number.isNaN(eid)) {
        onSelectEntity(eid);
      }
    },
    [onSelectEntity],
  );

  return (
    <div ref={containerRef} className="relative h-full w-full bg-canvas">
      <ReactFlow
        nodes={rfNodes}
        edges={rfEdges}
        nodeTypes={NODE_TYPES}
        edgeTypes={EDGE_TYPES}
        onNodeClick={handleNodeClick}
        onPaneClick={() => onSelectEntity(null)}
        minZoom={0.42}
        maxZoom={1.6}
        fitView
        fitViewOptions={{ padding: 0.06, maxZoom: 1.02 }}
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
            style={{ marginLeft: 52, marginBottom: 42, width: 168, height: 112 }}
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
      </ReactFlow>

      <button
        type="button"
        onClick={() => setShowMiniMap((v) => !v)}
        title={showMiniMap ? '隐藏小地图' : '显示小地图'}
        className={[
          'absolute bottom-[15px] left-[52px] z-20 inline-flex h-[30px] items-center gap-1.5 rounded-lg border px-2.5 text-[11px] font-medium shadow-sm backdrop-blur-sm transition',
          showMiniMap
            ? 'border-blue-300 bg-blue-50/95 text-blue-700'
            : 'border-slate-200 bg-white/95 text-ink-secondary hover:border-slate-300 hover:text-ink-primary',
        ].join(' ')}
      >
        <MapIcon className="h-3.5 w-3.5" />
        小地图
      </button>
    </div>
  );
}
