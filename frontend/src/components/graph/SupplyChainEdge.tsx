import {
  BaseEdge,
  EdgeLabelRenderer,
  Position,
  getBezierPath,
  useStore,
  type Edge,
  type EdgeProps,
} from '@xyflow/react';
import type { RelationType } from '../../types/graph';
import { clamp, getAdaptiveTextScale, getZoomLod } from '../../utils/zoomLod';

export interface SupplyChainEdgeData extends Record<string, unknown> {
  relationType: RelationType;
  edgeLabel: string;
  strength: 'CORE' | 'NORMAL';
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
  const zoom = useStore((s) => Math.round(s.transform[2] * 50) / 50);
  const lod = getZoomLod(zoom);
  const edgeLabelScale = getAdaptiveTextScale(zoom, 0.6, 0.92, 1.42);
  const edgeLabelPx = clamp((data?.isHighlighted ? 12.5 : 12) * edgeLabelScale, 12, 16);

  const relationType = data?.relationType ?? 'DIRECT_SUPPLY';
  const strength = data?.strength ?? 'NORMAL';
  const isHighlighted = Boolean(data?.isHighlighted);
  const isDimmed = Boolean(data?.isDimmed);
  const curveOffset = data?.curveOffset ?? 0;

  const isVerticalEdge =
    sourcePosition === Position.Top ||
    sourcePosition === Position.Bottom ||
    targetPosition === Position.Top ||
    targetPosition === Position.Bottom;

  const adjSourceX = isVerticalEdge ? sourceX + curveOffset : sourceX;
  const adjTargetX = isVerticalEdge ? targetX + curveOffset : targetX;
  const adjSourceY = isVerticalEdge ? sourceY : sourceY + curveOffset;
  const adjTargetY = isVerticalEdge ? targetY : targetY + curveOffset;

  const [edgePath, labelX, labelY] = getBezierPath({
    sourceX: adjSourceX,
    sourceY: adjSourceY,
    targetX: adjTargetX,
    targetY: adjTargetY,
    sourcePosition,
    targetPosition,
    curvature: 0.3,
  });

  const styleMeta = EDGE_PALETTE[relationType] ?? EDGE_PALETTE.DIRECT_SUPPLY;

  // Semantic zoom edge visibility when idle (no node selected):
  // - macro: emphasize CORE trunk arrows, fade secondary noise
  // - standard: quiet low-interference hairline, no labels
  // - detail: crisp subtle edges + gentle category labels revealed in-place
  let strokeColor = '#CBD5E1';
  let strokeWidth = 1.25;
  let opacity = 0.4;

  if (isHighlighted) {
    strokeColor = styleMeta.color;
    strokeWidth = 2.25;
    opacity = 1;
  } else if (isDimmed) {
    strokeColor = '#CBD5E1';
    strokeWidth = 1.2;
    opacity = 0.1;
  } else if (lod === 'macro') {
    if (strength === 'CORE') {
      strokeColor = '#94A3B8';
      strokeWidth = 1.9;
      opacity = 0.65;
    } else {
      strokeColor = '#CBD5E1';
      strokeWidth = 1;
      opacity = 0.1;
    }
  } else if (lod === 'detail') {
    strokeColor = '#94A3B8';
    strokeWidth = 1.45;
    opacity = 0.6;
  }

  const dashArray = isHighlighted
    ? styleMeta.dasharray ?? (relationType === 'DIRECT_SUPPLY' ? '10 3' : undefined)
    : relationType === 'EQUITY'
      ? '4 4'
      : undefined;

  const showLabel = Boolean(data?.edgeLabel) && (isHighlighted || (!isDimmed && lod === 'detail'));

  const labelShiftX = isVerticalEdge && curveOffset ? curveOffset * 1.15 : 0;
  const labelShiftY =
    !isVerticalEdge && curveOffset
      ? curveOffset * 0.65
      : isVerticalEdge && curveOffset
        ? curveOffset > 0
          ? 12
          : -12
        : 0;

  return (
    <>
      <BaseEdge
        id={id}
        path={edgePath}
        markerEnd={markerEnd}
        interactionWidth={0}
        className={isHighlighted && relationType !== 'EQUITY' ? 'edge-flow-active' : undefined}
        style={{
          stroke: strokeColor,
          strokeWidth,
          strokeDasharray: dashArray,
          opacity,
          pointerEvents: 'none',
          transition: 'opacity 220ms cubic-bezier(0.22, 1, 0.36, 1), stroke 180ms ease, stroke-width 180ms ease',
        }}
      />
      {showLabel && (
        <EdgeLabelRenderer>
          <div
            data-edge-label="true"
            data-adaptive-text="true"
            style={{
              position: 'absolute',
              transform: `translate(-50%, -50%) translate(${labelX + labelShiftX}px, ${labelY + labelShiftY}px)`,
              fontSize: `${edgeLabelPx.toFixed(1)}px`,
              pointerEvents: 'none',
            }}
            className={[
              'nodrag nopan z-20 whitespace-nowrap rounded-full border px-2 py-0.5 backdrop-blur-sm transition-opacity',
              isHighlighted
                ? 'border-slate-200/95 bg-white/95 font-medium text-ink-primary shadow-sm'
                : 'border-slate-200/80 bg-white/88 font-medium text-slate-600 shadow-xs',
            ].join(' ')}
          >
            {data?.edgeLabel}
          </div>
        </EdgeLabelRenderer>
      )}
    </>
  );
}
