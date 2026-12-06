import type { BandBox, PositionedEntity, SegmentBox } from './graphLayout';

export interface RoutePoint {
  x: number;
  y: number;
}

export interface SmartEdgeRoute {
  sourceHandle: 'top-out' | 'bottom-out' | 'left-out' | 'right-out';
  targetHandle: 'top-in' | 'bottom-in' | 'left-in' | 'right-in';
  /** Empty means use default smooth cubic bezier (already 100% unobstructed). */
  waypoints: RoutePoint[];
  /** Preferred anchor point for the floating edge label in open whitespace. */
  labelPoint: RoutePoint | null;
  mode: 'direct-bezier' | 'corridor';
}

const SAME_COL_X_TOL = 40;
const GUTTER_MARGIN = 14;

function findContainingSegment(
  pos: PositionedEntity,
  segments: SegmentBox[],
): SegmentBox | undefined {
  const cx = pos.x + pos.width / 2;
  const cy = pos.y + pos.height / 2;
  return segments.find(
    (s) =>
      s.layerCode === pos.layerCode &&
      cx >= s.x - 4 &&
      cx <= s.x + s.width + 4 &&
      cy >= s.y - 4 &&
      cy <= s.y + s.height + 4,
  );
}

function findBand(layerCode: string, bands: BandBox[]): BandBox | undefined {
  return bands.find((b) => b.layerCode === layerCode);
}

function hasCardBelowInColumn(
  pos: PositionedEntity,
  positions: Map<number, PositionedEntity>,
): boolean {
  for (const other of positions.values()) {
    if (other.entityId === pos.entityId || other.layerCode !== pos.layerCode) continue;
    if (Math.abs(other.x - pos.x) < SAME_COL_X_TOL && other.y > pos.y + pos.height * 0.5) {
      return true;
    }
  }
  return false;
}

function hasCardAboveInColumn(
  pos: PositionedEntity,
  positions: Map<number, PositionedEntity>,
): boolean {
  for (const other of positions.values()) {
    if (other.entityId === pos.entityId || other.layerCode !== pos.layerCode) continue;
    if (Math.abs(other.x - pos.x) < SAME_COL_X_TOL && other.y + other.height * 0.5 < pos.y) {
      return true;
    }
  }
  return false;
}

function hasCardHorizontallyBetween(
  src: PositionedEntity,
  tgt: PositionedEntity,
  positions: Map<number, PositionedEntity>,
): boolean {
  const minX = Math.min(src.x + src.width, tgt.x + tgt.width) + 4;
  const maxX = Math.max(src.x, tgt.x) - 4;
  if (maxX <= minX) return false;
  const minY = Math.min(src.y, tgt.y) - 10;
  const maxY = Math.max(src.y + src.height, tgt.y + tgt.height) + 10;

  for (const other of positions.values()) {
    if (other.entityId === src.entityId || other.entityId === tgt.entityId) continue;
    if (other.layerCode !== src.layerCode) continue;
    const oRight = other.x + other.width;
    const oBottom = other.y + other.height;
    if (oRight > minX && other.x < maxX && oBottom > minY && other.y < maxY) {
      return true;
    }
  }
  return false;
}

/**
 * Compute obstacle-free handle selection and corridor waypoints so edges travel
 * cleanly through vertical segment gutters and inter-band highways without
 * slicing across or hiding behind intervening node cards.
 */
export function computeSmartEdgeRoute(params: {
  srcPos: PositionedEntity;
  tgtPos: PositionedEntity;
  positions: Map<number, PositionedEntity>;
  segments: SegmentBox[];
  bands: BandBox[];
  laneIndex?: number;
  laneCount?: number;
  isHighlighted?: boolean;
}): SmartEdgeRoute {
  const {
    srcPos,
    tgtPos,
    positions,
    segments,
    bands,
    laneIndex = 0,
    laneCount = 1,
    isHighlighted = false,
  } = params;
  // Bundle idle edges cleanly onto shared subway-style bus tracks;
  // fan out only when highlighted so active penetration paths stay individually legible.
  const laneDelta = isHighlighted && laneCount > 1 ? (laneIndex - (laneCount - 1) / 2) * 14 : 0;

  const srcCx = srcPos.x + srcPos.width / 2;
  const srcCy = srcPos.y + srcPos.height / 2;
  const tgtCx = tgtPos.x + tgtPos.width / 2;
  const tgtCy = tgtPos.y + tgtPos.height / 2;

  const srcSeg = findContainingSegment(srcPos, segments);
  const tgtSeg = findContainingSegment(tgtPos, segments);
  const srcBand = findBand(srcPos.layerCode, bands);
  const tgtBand = findBand(tgtPos.layerCode, bands);

  // ------------------------------------------------------------------
  // 1. Same-layer edges (typically midstream wings <-> core anchor / relay)
  // ------------------------------------------------------------------
  if (srcPos.layerCode === tgtPos.layerCode) {
    const sameColumn = Math.abs(srcPos.x - tgtPos.x) < SAME_COL_X_TOL;
    if (sameColumn) {
      const goingDown = srcPos.y < tgtPos.y;
      return {
        sourceHandle: goingDown ? 'bottom-out' : 'top-out',
        targetHandle: goingDown ? 'top-in' : 'bottom-in',
        waypoints: [],
        labelPoint: null,
        mode: 'direct-bezier',
      };
    }

    const blockedHorizontally = hasCardHorizontallyBetween(srcPos, tgtPos, positions);
    const goingRight = srcCx < tgtCx;

    if (!blockedHorizontally) {
      return {
        sourceHandle: goingRight ? 'right-out' : 'left-out',
        targetHandle: goingRight ? 'left-in' : 'right-in',
        waypoints: [],
        labelPoint: null,
        mode: 'direct-bezier',
      };
    }

    // Obstacle column stands between src and tgt -> route cleanly through open band corridor above or below
    const bandTop = srcBand ? srcBand.y : Math.min(srcPos.y, tgtPos.y) - 48;
    const bandContentTop = srcBand ? srcBand.y + 62 : Math.min(srcPos.y, tgtPos.y) - 24;
    const bandBottom = srcBand ? srcBand.y + srcBand.height : Math.max(srcPos.y + srcPos.height, tgtPos.y + tgtPos.height) + 48;
    const bandMidY = (bandContentTop + bandBottom) / 2;
    const routeAbove = srcCy <= bandMidY + 6;

    // Open corridor strictly above all segment boxes (just below band header) or strictly below all cards
    const corridorY = routeAbove
      ? (srcBand ? srcBand.y + 42 : bandTop + 14) + Math.max(-8, Math.min(8, laneDelta * 0.6))
      : bandBottom + 16 + Math.max(-8, Math.min(8, laneDelta * 0.6));

    const blockedVertAtSrc = routeAbove
      ? hasCardAboveInColumn(srcPos, positions)
      : hasCardBelowInColumn(srcPos, positions);
    const blockedVertAtTgt = routeAbove
      ? hasCardAboveInColumn(tgtPos, positions)
      : hasCardBelowInColumn(tgtPos, positions);

    const waypoints: RoutePoint[] = [];
    let sourceHandle: SmartEdgeRoute['sourceHandle'];
    let targetHandle: SmartEdgeRoute['targetHandle'];

    // Source exit into corridor
    if (!blockedVertAtSrc) {
      sourceHandle = routeAbove ? 'top-out' : 'bottom-out';
      const exitX = srcCx;
      waypoints.push({ x: exitX, y: corridorY });
    } else {
      sourceHandle = goingRight ? 'right-out' : 'left-out';
      const gutterX = goingRight
        ? (srcSeg ? srcSeg.x + srcSeg.width + GUTTER_MARGIN : srcPos.x + srcPos.width + GUTTER_MARGIN)
        : (srcSeg ? srcSeg.x - GUTTER_MARGIN : srcPos.x - GUTTER_MARGIN);
      waypoints.push({ x: gutterX, y: srcCy });
      waypoints.push({ x: gutterX, y: corridorY });
    }

    // Target entry from corridor
    if (!blockedVertAtTgt) {
      targetHandle = routeAbove ? 'top-in' : 'bottom-in';
      const entryX = tgtCx + Math.max(-44, Math.min(44, laneDelta * 1.6));
      waypoints.push({ x: entryX, y: corridorY });
    } else {
      targetHandle = goingRight ? 'left-in' : 'right-in';
      const entryGutterX = goingRight
        ? (tgtSeg ? tgtSeg.x - GUTTER_MARGIN : tgtPos.x - GUTTER_MARGIN)
        : (tgtSeg ? tgtSeg.x + tgtSeg.width + GUTTER_MARGIN : tgtPos.x + tgtPos.width + GUTTER_MARGIN);
      waypoints.push({ x: entryGutterX, y: corridorY });
      waypoints.push({ x: entryGutterX, y: tgtCy });
    }

    const midX =
      waypoints.length >= 2
        ? (waypoints[waypoints.length - 2].x + waypoints[waypoints.length - 1].x) / 2
        : (srcCx + tgtCx) / 2;

    return {
      sourceHandle,
      targetHandle,
      waypoints,
      labelPoint: { x: midX, y: corridorY },
      mode: 'corridor',
    };
  }

  // ------------------------------------------------------------------
  // 2. Cross-band edges (upstream <-> midstream <-> downstream)
  // ------------------------------------------------------------------
  const goingDown = srcCy <= tgtCy;
  const blockedSrc = goingDown
    ? hasCardBelowInColumn(srcPos, positions)
    : hasCardAboveInColumn(srcPos, positions);
  const blockedTgt = goingDown
    ? hasCardAboveInColumn(tgtPos, positions)
    : hasCardBelowInColumn(tgtPos, positions);

  // Determine open inter-band highway Y strictly between the two bands
  let highwayY: number;
  if (goingDown) {
    const upperBottom = srcBand ? srcBand.y + srcBand.height : srcPos.y + srcPos.height;
    const lowerTop = tgtBand ? tgtBand.y : tgtPos.y;
    const gap = Math.max(lowerTop - upperBottom, 36);
    const clampedShift = Math.max(-(gap * 0.34), Math.min(gap * 0.34, laneDelta));
    highwayY = upperBottom + gap * 0.5 + clampedShift;
  } else {
    const upperBottom = tgtBand ? tgtBand.y + tgtBand.height : tgtPos.y + tgtPos.height;
    const lowerTop = srcBand ? srcBand.y : srcPos.y;
    const gap = Math.max(lowerTop - upperBottom, 36);
    const clampedShift = Math.max(-(gap * 0.34), Math.min(gap * 0.34, laneDelta));
    highwayY = upperBottom + gap * 0.5 + clampedShift;
  }

  // If neither source nor target is blocked vertically by another card in its own column,
  // route cleanly through the inter-band highway with gentle rounded turns (or direct bezier if aligned)
  if (!blockedSrc && !blockedTgt) {
    const dx = Math.abs(srcCx - tgtCx);
    if (dx < 24) {
      return {
        sourceHandle: goingDown ? 'bottom-out' : 'top-out',
        targetHandle: goingDown ? 'top-in' : 'bottom-in',
        waypoints: [],
        labelPoint: { x: (srcCx + tgtCx) / 2, y: highwayY },
        mode: 'direct-bezier',
      };
    }
    return {
      sourceHandle: goingDown ? 'bottom-out' : 'top-out',
      targetHandle: goingDown ? 'top-in' : 'bottom-in',
      waypoints: [
        { x: srcCx, y: highwayY },
        { x: tgtCx, y: highwayY },
      ],
      labelPoint: { x: (srcCx + tgtCx) / 2, y: highwayY },
      mode: 'corridor',
    };
  }

  const waypoints: RoutePoint[] = [];
  let sourceHandle: SmartEdgeRoute['sourceHandle'];
  let targetHandle: SmartEdgeRoute['targetHandle'];
  let highwayStartX = srcCx;
  let highwayEndX = tgtCx;

  // Source exit: if cards sit in front of src in its column, slip out the side into the vertical segment gutter
  if (!blockedSrc) {
    sourceHandle = goingDown ? 'bottom-out' : 'top-out';
    waypoints.push({ x: srcCx, y: highwayY });
  } else {
    const exitRight = srcCx <= tgtCx;
    sourceHandle = exitRight ? 'right-out' : 'left-out';
    const gutterShift = Math.max(-5, Math.min(5, laneDelta * 0.4));
    const gutterX = exitRight
      ? (srcSeg ? srcSeg.x + srcSeg.width + GUTTER_MARGIN : srcPos.x + srcPos.width + GUTTER_MARGIN) + gutterShift
      : (srcSeg ? srcSeg.x - GUTTER_MARGIN : srcPos.x - GUTTER_MARGIN) - gutterShift;
    highwayStartX = gutterX;
    waypoints.push({ x: gutterX, y: srcCy });
    waypoints.push({ x: gutterX, y: highwayY });
  }

  // Target entry: if cards sit in front of tgt in its column, travel down/up the segment gutter and enter from the side
  if (!blockedTgt) {
    targetHandle = goingDown ? 'top-in' : 'bottom-in';
    const entrySpread = Math.max(-40, Math.min(40, laneDelta * 1.2));
    highwayEndX = tgtCx + entrySpread;
    waypoints.push({ x: highwayEndX, y: highwayY });
  } else {
    const enterFromLeft = srcCx <= tgtCx;
    targetHandle = enterFromLeft ? 'left-in' : 'right-in';
    const gutterShift = Math.max(-5, Math.min(5, laneDelta * 0.4));
    const entryGutterX = enterFromLeft
      ? (tgtSeg ? tgtSeg.x - GUTTER_MARGIN : tgtPos.x - GUTTER_MARGIN) - gutterShift
      : (tgtSeg ? tgtSeg.x + tgtSeg.width + GUTTER_MARGIN : tgtPos.x + tgtPos.width + GUTTER_MARGIN) + gutterShift;
    highwayEndX = entryGutterX;
    waypoints.push({ x: entryGutterX, y: highwayY });
    waypoints.push({ x: entryGutterX, y: tgtCy });
  }

  return {
    sourceHandle,
    targetHandle,
    waypoints,
    labelPoint: { x: (highwayStartX + highwayEndX) / 2, y: highwayY },
    mode: 'corridor',
  };
}

/**
 * Build a silky smooth SVG path with quadratic-bezier rounded corners through
 * start -> waypoints -> end. Avoids jagged 90-degree corners while staying strictly
 * inside the computed obstacle-free corridors.
 */
export function buildSmoothCorridorPath(
  start: RoutePoint,
  waypoints: RoutePoint[],
  end: RoutePoint,
  cornerRadius = 16,
): string {
  const raw = [start, ...waypoints, end];
  // Deduplicate near-identical consecutive points
  const pts: RoutePoint[] = [];
  for (const p of raw) {
    const prev = pts[pts.length - 1];
    if (!prev || Math.hypot(p.x - prev.x, p.y - prev.y) > 1.5) {
      pts.push(p);
    }
  }
  if (pts.length < 2) {
    return `M ${start.x.toFixed(1)} ${start.y.toFixed(1)} L ${end.x.toFixed(1)} ${end.y.toFixed(1)}`;
  }
  if (pts.length === 2) {
    return `M ${pts[0].x.toFixed(1)} ${pts[0].y.toFixed(1)} L ${pts[1].x.toFixed(1)} ${pts[1].y.toFixed(1)}`;
  }

  const cmds: string[] = [`M ${pts[0].x.toFixed(1)} ${pts[0].y.toFixed(1)}`];

  for (let i = 1; i < pts.length - 1; i++) {
    const prev = pts[i - 1];
    const curr = pts[i];
    const next = pts[i + 1];

    const v1x = curr.x - prev.x;
    const v1y = curr.y - prev.y;
    const v2x = next.x - curr.x;
    const v2y = next.y - curr.y;

    const len1 = Math.hypot(v1x, v1y);
    const len2 = Math.hypot(v2x, v2y);

    if (len1 < 1 || len2 < 1) {
      cmds.push(`L ${curr.x.toFixed(1)} ${curr.y.toFixed(1)}`);
      continue;
    }

    const r = Math.min(cornerRadius, len1 * 0.45, len2 * 0.45);
    const inX = curr.x - (v1x / len1) * r;
    const inY = curr.y - (v1y / len1) * r;
    const outX = curr.x + (v2x / len2) * r;
    const outY = curr.y + (v2y / len2) * r;

    cmds.push(`L ${inX.toFixed(1)} ${inY.toFixed(1)}`);
    cmds.push(`Q ${curr.x.toFixed(1)} ${curr.y.toFixed(1)} ${outX.toFixed(1)} ${outY.toFixed(1)}`);
  }

  const last = pts[pts.length - 1];
  cmds.push(`L ${last.x.toFixed(1)} ${last.y.toFixed(1)}`);
  return cmds.join(' ');
}

export interface LabelAnchorInput {
  id: number;
  x: number;
  y: number;
  text: string;
}

/**
 * Resolve pairwise bounding-box overlaps among active edge labels so parallel
 * or converging highlighted paths never stack pills on top of each other.
 */
export function resolveEdgeLabelCollisions(
  labels: LabelAnchorInput[],
): Map<number, RoutePoint> {
  const result = new Map<number, RoutePoint>();
  if (labels.length === 0) return result;

  interface BoxItem {
    id: number;
    x: number;
    y: number;
    halfW: number;
    halfH: number;
  }

  const boxes: BoxItem[] = labels.map((l) => ({
    id: l.id,
    x: l.x,
    y: l.y,
    halfW: Math.max(36, (l.text.length * 13 + 24) / 2),
    halfH: 15,
  }));

  // Deterministic order: left-to-right, top-to-bottom
  boxes.sort((a, b) => a.x - b.x || a.y - b.y || a.id - b.id);

  const PAD_X = 8;
  const PAD_Y = 6;
  const STEP_Y = 32;

  for (let iter = 0; iter < 6; iter++) {
    let moved = false;
    for (let i = 0; i < boxes.length; i++) {
      for (let j = i + 1; j < boxes.length; j++) {
        const a = boxes[i];
        const b = boxes[j];
        const overlapX = a.halfW + b.halfW + PAD_X - Math.abs(a.x - b.x);
        const overlapY = a.halfH + b.halfH + PAD_Y - Math.abs(a.y - b.y);
        if (overlapX > 0 && overlapY > 0) {
          const push = Math.max(overlapY / 2 + 2, STEP_Y / 2);
          if (a.y <= b.y) {
            a.y -= push;
            b.y += push;
          } else {
            a.y += push;
            b.y -= push;
          }
          moved = true;
        }
      }
    }
    if (!moved) break;
  }

  for (const box of boxes) {
    result.set(box.id, { x: box.x, y: box.y });
  }
  return result;
}
