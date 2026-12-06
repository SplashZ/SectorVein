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
import { buildSmoothCorridorPath, type RoutePoint } from '../../utils/edgeRouting';
import { clamp, getAdaptiveTextScale, getZoomLod } from '../../utils/zoomLod';

export interface SupplyChainEdgeData extends Record<string, unknown> {
  relationType: RelationType;
  edgeLabel: string;
  strength: 'CORE' | 'NORMAL';
  isHighlighted: boolean;
  isDimmed: boolean;
  isHoverSoftened?: boolean;
  allowLabel?: boolean;
  curveOffset?: number;
  waypoints?: RoutePoint[];
  labelPoint?: RoutePoint | null;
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
  const edgeLabelScale = getAdaptiveTextScale(zoom, 0.6, 0.92, 1.38);
  const edgeLabelPx = clamp(12.5 * edgeLabelScale, 12, 15);

  const relationType = data?.relationType ?? 'DIRECT_SUPPLY';
  const strength = data?.strength ?? 'NORMAL';
  const isHighlighted = Boolean(data?.isHighlighted);
  const isDimmed = Boolean(data?.isDimmed);
  const isHoverSoftened = Boolean(data?.isHoverSoftened);
  const allowLabel = data?.allowLabel ?? true;
  const curveOffset = data?.curveOffset ?? 0;
  const waypoints = data?.waypoints ?? [];
  const customLabelPoint = data?.labelPoint ?? null;

  const isVerticalEdge =
    sourcePosition === Position.Top ||
    sourcePosition === Position.Bottom ||
    targetPosition === Position.Top ||
    targetPosition === Position.Bottom;

  const adjSourceX = isVerticalEdge ? sourceX + curveOffset : sourceX;
  const adjTargetX = isVerticalEdge ? targetX + curveOffset : targetX;
  const adjSourceY = isVerticalEdge ? sourceY : sourceY + curveOffset;
  const adjTargetY = isVerticalEdge ? targetY : targetY + curveOffset;

  let edgePath: string;
  let labelX: number;
  let labelY: number;

  if (waypoints.length > 0) {
    edgePath = buildSmoothCorridorPath(
      { x: adjSourceX, y: adjSourceY },
      waypoints,
      { x: adjTargetX, y: adjTargetY },
      16,
    );
    if (customLabelPoint) {
      labelX = customLabelPoint.x;
      labelY = customLabelPoint.y;
    } else {
      const mid = waypoints[Math.floor(waypoints.length / 2)];
      labelX = mid.x;
      labelY = mid.y;
    }
  } else {
    const [bezierPath, bx, by] = getBezierPath({
      sourceX: adjSourceX,
      sourceY: adjSourceY,
      targetX: adjTargetX,
      targetY: adjTargetY,
      sourcePosition,
      targetPosition,
      curvature: 0.3,
    });
    edgePath = bezierPath;
    labelX = customLabelPoint ? customLabelPoint.x : bx;
    labelY = customLabelPoint ? customLabelPoint.y : by;
  }

  const styleMeta = EDGE_PALETTE[relationType] ?? EDGE_PALETTE.DIRECT_SUPPLY;

  // Balanced legibility across all zoom levels without flicker:
  // - Idle bundled trunks & normal edges stay clearly legible along open corridors
  // - Hover gently emphasizes only the active path while softening others calmly (no strobe)
  // - Click selection locks focus and dims unrelated paths cleanly
  let strokeColor = strength === 'CORE' ? '#64748B' : '#94A3B8';
  let strokeWidth = strength === 'CORE' ? 1.95 : 1.4;
  let opacity = strength === 'CORE' ? 0.8 : 0.52;

  if (isHighlighted) {
    strokeColor = styleMeta.color;
    strokeWidth = 2.85;
    opacity = 1;
  } else if (isDimmed) {
    strokeColor = '#CBD5E1';
    strokeWidth = 1.1;
    opacity = 0.12;
  } else if (isHoverSoftened) {
    strokeColor = strength === 'CORE' ? '#94A3B8' : '#CBD5E1';
    strokeWidth = strength === 'CORE' ? 1.5 : 1.15;
    opacity = strength === 'CORE' ? 0.36 : 0.24;
  } else if (lod === 'macro') {
    if (strength === 'CORE') {
      strokeColor = '#64748B';
      strokeWidth = 2.1;
      opacity = 0.82;
    } else {
      strokeColor = '#94A3B8';
      strokeWidth = 1.25;
      opacity = 0.38;
    }
  } else if (lod === 'detail') {
    strokeColor = strength === 'CORE' ? '#475569' : '#64748B';
    strokeWidth = strength === 'CORE' ? 2.05 : 1.5;
    opacity = strength === 'CORE' ? 0.82 : 0.58;
  }

  const dashArray = isHighlighted
    ? styleMeta.dasharray ?? (relationType === 'DIRECT_SUPPLY' ? '10 3' : undefined)
    : relationType === 'EQUITY'
      ? '5 4'
      : relationType === 'INDIRECT_SUPPLY'
        ? '6 4'
        : undefined;

  // Strictly show edge labels ONLY on focused (hovered/clicked) paths — never flood detail zoom!
  const showLabel = Boolean(data?.edgeLabel) && isHighlighted && allowLabel;

  return (
    <>
      {isHighlighted && (
        <path
          d={edgePath}
          fill="none"
          stroke="#FFFFFF"
          strokeWidth={strokeWidth + 4.4}
          strokeLinecap="round"
          strokeLinejoin="round"
          style={{
            opacity: 0.94,
            pointerEvents: 'none',
          }}
        />
      )}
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
          transition: 'opacity 180ms cubic-bezier(0.22, 1, 0.36, 1), stroke 160ms ease, stroke-width 160ms ease',
        }}
      />
      {showLabel && (
        <EdgeLabelRenderer>
          <div
            data-edge-label="true"
            data-adaptive-text="true"
            style={{
              position: 'absolute',
              transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)`,
              fontSize: `${edgeLabelPx.toFixed(1)}px`,
              pointerEvents: 'none',
            }}
            className="nodrag nopan z-50 whitespace-nowrap rounded-full border border-blue-200/95 bg-white/98 px-2.5 py-0.5 font-semibold text-ink-primary shadow-md backdrop-blur-sm transition-opacity"
          >
            {data?.edgeLabel}
          </div>
        </EdgeLabelRenderer>
      )}
    </>
  );
}
