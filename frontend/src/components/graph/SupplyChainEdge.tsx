import {
  BaseEdge,
  EdgeLabelRenderer,
  getBezierPath,
  type Edge,
  type EdgeProps,
} from '@xyflow/react';
import type { RelationType } from '../../types/graph';

export interface SupplyChainEdgeData extends Record<string, unknown> {
  relationType: RelationType;
  edgeLabel: string;
  isHighlighted: boolean;
  isDimmed: boolean;
  curveOffset?: number;
}

const EDGE_PALETTE: Record<RelationType, { color: string; dasharray?: string }> = {
  DIRECT_SUPPLY: { color: '#2563EB' },
  INDIRECT_SUPPLY: { color: '#0284C7', dasharray: '6 4' },
  EQUITY: { color: '#D97706', dasharray: '8 4 2 4' },
  ECOSYSTEM: { color: '#0D9488' },
};

export function SupplyChainEdge({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  data,
  markerEnd,
}: EdgeProps<Edge<SupplyChainEdgeData>>) {
  const relationType = data?.relationType ?? 'DIRECT_SUPPLY';
  const isHighlighted = Boolean(data?.isHighlighted);
  const isDimmed = Boolean(data?.isDimmed);
  const curveOffset = data?.curveOffset ?? 0;

  // Offset parallel/opposing edges cleanly vertically so they never collide
  const adjSourceY = sourceY + curveOffset;
  const adjTargetY = targetY + curveOffset;

  const [edgePath, labelX, labelY] = getBezierPath({
    sourceX,
    sourceY: adjSourceY,
    targetX,
    targetY: adjTargetY,
    sourcePosition,
    targetPosition,
    curvature: 0.28,
  });

  const styleMeta = EDGE_PALETTE[relationType] ?? EDGE_PALETTE.DIRECT_SUPPLY;
  const strokeColor = isHighlighted ? styleMeta.color : '#CBD5E1';
  const strokeWidth = isHighlighted ? 2.25 : 1.25;
  const opacity = isHighlighted ? 1 : isDimmed ? 0.12 : 0.44;
  const dashArray = isHighlighted
    ? styleMeta.dasharray ?? (relationType === 'DIRECT_SUPPLY' ? '10 3' : undefined)
    : relationType === 'EQUITY'
      ? '4 4'
      : undefined;

  return (
    <>
      <BaseEdge
        id={id}
        path={edgePath}
        markerEnd={markerEnd}
        className={isHighlighted && relationType !== 'EQUITY' ? 'edge-flow-active' : undefined}
        style={{
          stroke: strokeColor,
          strokeWidth,
          strokeDasharray: dashArray,
          opacity,
          transition: 'opacity 220ms cubic-bezier(0.22, 1, 0.36, 1), stroke 180ms ease, stroke-width 180ms ease',
        }}
      />
      {/* Strict anti-clutter rule: edge labels ONLY appear on focused penetration paths */}
      {isHighlighted && data?.edgeLabel && (
        <EdgeLabelRenderer>
          <div
            style={{
              position: 'absolute',
              transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY + (curveOffset ? curveOffset * 0.55 : 0)}px)`,
              pointerEvents: 'none',
            }}
            className="nodrag nopan z-20 rounded-full border border-slate-200/95 bg-white/95 px-2 py-0.5 text-[10px] font-medium text-ink-primary shadow-sm backdrop-blur-sm"
          >
            {data.edgeLabel}
          </div>
        </EdgeLabelRenderer>
      )}
    </>
  );
}
