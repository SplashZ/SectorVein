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
import { computeGroupedSwimlaneLayout } from '../../utils/graphLayout';
import type { HighlightResult } from '../../utils/graphTraversal';
import { LaneBackdropNode, SegmentBackdropNode } from './BackdropNodes';
import { CoreAnchorNode, RelayEntityNode, StockEntityNode } from './EntityNodes';
import { SupplyChainEdge, type SupplyChainEdgeData } from './SupplyChainEdge';

const NODE_TYPES = {
  laneBackdrop: LaneBackdropNode,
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
  resetSignal: number;
  onSelectEntity: (entityId: number | null) => void;
}

export function SupplyChainCanvas({
  layers,
  nodes,
  edges,
  selectedEntityId,
  highlight,
  resetSignal,
  onSelectEntity,
}: SupplyChainCanvasProps) {
  const { fitView, setViewport } = useReactFlow();
  const containerRef = useRef<HTMLDivElement>(null);
  const [showMiniMap, setShowMiniMap] = useState(false);

  const layout = useMemo(() => computeGroupedSwimlaneLayout(layers, nodes), [layers, nodes]);

  const hasSelection = selectedEntityId !== null;

  const rfNodes = useMemo<Node[]>(() => {
    const backdropLanes: Node[] = layout.lanes.map((lane) => ({
      id: lane.id,
      type: 'laneBackdrop',
      position: { x: lane.x, y: lane.y },
      data: {
        layerCode: lane.layerCode,
        title: lane.title,
        count: lane.count,
        width: lane.width,
        height: lane.height,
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
        layerCode: seg.layerCode,
        title: seg.title,
        count: seg.count,
        width: seg.width,
        height: seg.height,
      },
      draggable: false,
      selectable: false,
      connectable: false,
      zIndex: -10,
    }));

    const entityNodes: Node[] = nodes.map((entity) => {
      const pos = layout.positions.get(entity.entity_id) ?? {
        entityId: entity.entity_id,
        x: 0,
        y: 0,
        width: 224,
        height: 92,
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

    return [...backdropLanes, ...backdropSegments, ...entityNodes];
  }, [layout, nodes, selectedEntityId, highlight, hasSelection]);

  const rfEdges = useMemo<Edge<SupplyChainEdgeData>[]>(() => {
    const pairIndices = new Map<number, { idx: number; total: number }>();
    const pairGroups = new Map<string, number[]>();

    for (const edge of edges) {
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

    return edges.map((edge) => {
      const srcPos = layout.positions.get(edge.source_entity_id);
      const tgtPos = layout.positions.get(edge.target_entity_id);

      let sourceHandle = 'right-out';
      let targetHandle = 'left-in';

      if (srcPos && tgtPos) {
        const sameColumn = Math.abs(srcPos.x - tgtPos.x) < 48;
        if (sameColumn) {
          if (srcPos.y > tgtPos.y) {
            sourceHandle = 'top-out';
            targetHandle = 'bottom-in';
          } else {
            sourceHandle = 'bottom-out';
            targetHandle = 'top-in';
          }
        } else if (srcPos.x > tgtPos.x) {
          sourceHandle = 'left-out';
          targetHandle = 'right-in';
        }
      }

      const isHighlighted = highlight.highlightedEdgeIds.has(edge.id);
      const isDimmed = hasSelection && !isHighlighted;

      const groupMeta = pairIndices.get(edge.id);
      let curveOffset = 0;
      if (groupMeta && groupMeta.total > 1) {
        curveOffset = (groupMeta.idx - (groupMeta.total - 1) / 2) * 28;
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

  // Fit full graph cleanly on initial load or explicit reset
  useEffect(() => {
    const timer = setTimeout(() => {
      fitView({ padding: 0.08, duration: 340, maxZoom: 1.02 });
    }, 60);
    return () => clearTimeout(timer);
  }, [fitView, resetSignal, nodes.length]);

  // Cinematic path framing: fit the ENTIRE highlighted penetration path cleanly into
  // the LEFT visible area (0 .. viewportWidth - DRAWER_WIDTH) so neither the selected
  // card nor its connected anchor/relay is occluded by the 440px drawer.
  useEffect(() => {
    if (selectedEntityId === null) return;
    const container = containerRef.current;
    if (!container) return;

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
    const availW = Math.max(rect.width - DRAWER_WIDTH - 96, 360);
    const availH = Math.max(rect.height - 96, 320);
    const boxW = Math.max(maxX - minX, 240);
    const boxH = Math.max(maxY - minY, 120);

    const zoom = Math.min(Math.max(Math.min(availW / boxW, availH / boxH), 0.62), 1.02);
    const boxCenterX = (minX + maxX) / 2;
    const boxCenterY = (minY + maxY) / 2;

    const targetScreenCenterX = (rect.width - DRAWER_WIDTH) / 2;
    const targetScreenCenterY = rect.height / 2;

    const vpX = targetScreenCenterX - boxCenterX * zoom;
    const vpY = targetScreenCenterY - boxCenterY * zoom;

    setViewport({ x: vpX, y: vpY, zoom }, { duration: 360 });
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
        minZoom={0.45}
        maxZoom={1.6}
        fitView
        fitViewOptions={{ padding: 0.08, maxZoom: 1.02 }}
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

      {/* Collapsible MiniMap toggle button cleanly tucked beside bottom-left controls */}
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
