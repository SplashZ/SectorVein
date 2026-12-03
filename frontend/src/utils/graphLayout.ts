import type { GraphNodeData, ThemeLayer } from '../types/graph';

export const CARD_DIMENSIONS = {
  A_SHARE: { width: 224, height: 92 },
  CORE_ANCHOR: { width: 240, height: 108 },
  UNLISTED: { width: 204, height: 68 },
} as const;

export interface SegmentBox {
  id: string;
  layerCode: string;
  title: string;
  count: number;
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface LaneBox {
  id: string;
  layerCode: string;
  title: string;
  count: number;
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface PositionedEntity {
  entityId: number;
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface LayoutResult {
  lanes: LaneBox[];
  segments: SegmentBox[];
  positions: Map<number, PositionedEntity>;
}

const LANE_HEADER_H = 50;
const LANE_PAD_X = 20;
const LANE_PAD_BOTTOM = 22;
const LANE_GAP_X = 112;

const SEG_HEADER_H = 30;
const SEG_PAD_X = 14;
const SEG_PAD_BOTTOM = 14;
const SEG_GAP_Y = 18;
const CARD_GAP_X = 18;
const CARD_GAP_Y = 14;
const MID_COL_GAP_X = 86;

function groupBySegment(nodes: GraphNodeData[]): Array<{ segment: string; items: GraphNodeData[] }> {
  const map = new Map<string, GraphNodeData[]>();
  for (const node of nodes) {
    const list = map.get(node.sub_segment) ?? [];
    list.push(node);
    map.set(node.sub_segment, list);
  }
  const groups = Array.from(map.entries()).map(([segment, items]) => ({ segment, items }));
  // Keep A_SHARE OEM groups on top, UNLISTED relays immediately above EQUITY groups so
  // relay-to-equity connections flow cleanly vertically without crossing OEM cards.
  const rank = (items: GraphNodeData[]): number => {
    if (items.some((n) => n.entity_type === 'UNLISTED')) return 1;
    if (items.every((n) => n.relation_tier === 'EQUITY')) return 2;
    return 0;
  };
  return groups.sort((a, b) => rank(a.items) - rank(b.items));
}

function layoutSegmentColumn(
  layerCode: string,
  groups: Array<{ segment: string; items: GraphNodeData[] }>,
  startX: number,
  startY: number,
  maxPerCol = 4,
): {
  segments: SegmentBox[];
  positions: PositionedEntity[];
  width: number;
  height: number;
} {
  const segments: SegmentBox[] = [];
  const positions: PositionedEntity[] = [];

  // First pass: measure max column width so all segment cards align cleanly
  let maxSegWidth = 252;
  const measured = groups.map((g) => {
    const cols = g.items.length > maxPerCol ? 2 : 1;
    const rows = Math.ceil(g.items.length / cols);
    const maxCardW = Math.max(...g.items.map((item) => CARD_DIMENSIONS[item.entity_type].width));
    const maxCardH = Math.max(...g.items.map((item) => CARD_DIMENSIONS[item.entity_type].height));
    const segW = SEG_PAD_X * 2 + cols * maxCardW + (cols - 1) * CARD_GAP_X;
    const segH = SEG_HEADER_H + rows * maxCardH + (rows - 1) * CARD_GAP_Y + SEG_PAD_BOTTOM;
    if (segW > maxSegWidth) maxSegWidth = segW;
    return { ...g, cols, rows, maxCardW, maxCardH, segH };
  });

  let cursorY = startY;
  for (const m of measured) {
    segments.push({
      id: `seg-${layerCode}-${m.segment}`,
      layerCode,
      title: m.segment,
      count: m.items.length,
      x: startX,
      y: cursorY,
      width: maxSegWidth,
      height: m.segH,
    });

    m.items.forEach((item, idx) => {
      const col = idx % m.cols;
      const row = Math.floor(idx / m.cols);
      const dims = CARD_DIMENSIONS[item.entity_type];
      const cellX = startX + SEG_PAD_X + col * (m.maxCardW + CARD_GAP_X);
      const cellY = cursorY + SEG_HEADER_H + row * (m.maxCardH + CARD_GAP_Y);
      // Center narrower relay cards horizontally within the segment column
      const offsetX = Math.round((maxSegWidth - SEG_PAD_X * 2 - (m.cols * m.maxCardW + (m.cols - 1) * CARD_GAP_X)) / 2) +
        Math.round((m.maxCardW - dims.width) / 2);

      positions.push({
        entityId: item.entity_id,
        x: cellX + Math.max(0, offsetX),
        y: cellY,
        width: dims.width,
        height: dims.height,
      });
    });

    cursorY += m.segH + SEG_GAP_Y;
  }

  const totalHeight = measured.length > 0 ? cursorY - startY - SEG_GAP_Y : 0;
  return { segments, positions, width: maxSegWidth, height: totalHeight };
}

/**
 * Deterministic grouped swimlane layout engine.
 * Guarantees 0 node bounding-box overlaps and left-to-right editorial hierarchy:
 * Upstream -> [Midstream Core Anchor | Midstream OEMs & Relays] -> Downstream.
 */
export function computeGroupedSwimlaneLayout(
  layers: ThemeLayer[],
  nodes: GraphNodeData[],
): LayoutResult {
  const lanes: LaneBox[] = [];
  const segments: SegmentBox[] = [];
  const positions = new Map<number, PositionedEntity>();

  const sortedLayers = [...layers].sort((a, b) => a.sort_order - b.sort_order);
  const nodesByLayer = new Map<string, GraphNodeData[]>();
  for (const node of nodes) {
    const list = nodesByLayer.get(node.layer_code) ?? [];
    list.push(node);
    nodesByLayer.set(node.layer_code, list);
  }

  // First compute internal layout of each lane relative to (0, 0)
  const laneDrafts: Array<{
    layer: ThemeLayer;
    count: number;
    width: number;
    contentHeight: number;
    relSegments: SegmentBox[];
    relPositions: PositionedEntity[];
  }> = [];

  for (const layer of sortedLayers) {
    const laneNodes = nodesByLayer.get(layer.code) ?? [];
    const anchorNodes = laneNodes.filter((n) => n.entity_type === 'CORE_ANCHOR');
    const otherNodes = laneNodes.filter((n) => n.entity_type !== 'CORE_ANCHOR');

    // Midstream split: Core Anchor on left sub-column, OEMs & relays on right sub-column
    if (anchorNodes.length > 0 && otherNodes.length > 0) {
      const rightGroups = groupBySegment(otherNodes);
      const rightCol = layoutSegmentColumn(layer.code, rightGroups, 0, 0);
      const anchor = anchorNodes[0];
      const anchorDims = CARD_DIMENSIONS.CORE_ANCHOR;
      const contentH = Math.max(rightCol.height, anchorDims.height);
      const anchorY = Math.round((contentH - anchorDims.height) / 2);

      const shiftedRightSegments = rightCol.segments.map((s) => ({
        ...s,
        x: s.x + anchorDims.width + MID_COL_GAP_X,
      }));
      const shiftedRightPositions = rightCol.positions.map((p) => ({
        ...p,
        x: p.x + anchorDims.width + MID_COL_GAP_X,
      }));

      laneDrafts.push({
        layer,
        count: laneNodes.length,
        width: LANE_PAD_X * 2 + anchorDims.width + MID_COL_GAP_X + rightCol.width,
        contentHeight: contentH,
        relSegments: shiftedRightSegments,
        relPositions: [
          {
            entityId: anchor.entity_id,
            x: 0,
            y: anchorY,
            width: anchorDims.width,
            height: anchorDims.height,
          },
          ...shiftedRightPositions,
        ],
      });
    } else {
      const groups = groupBySegment(laneNodes);
      const col = layoutSegmentColumn(layer.code, groups, 0, 0);
      laneDrafts.push({
        layer,
        count: laneNodes.length,
        width: LANE_PAD_X * 2 + Math.max(col.width, 260),
        contentHeight: Math.max(col.height, 140),
        relSegments: col.segments,
        relPositions: col.positions,
      });
    }
  }

  const maxContentH = Math.max(...laneDrafts.map((d) => d.contentHeight), 260);
  const unifiedLaneH = LANE_HEADER_H + maxContentH + LANE_PAD_BOTTOM;

  let cursorX = 36;
  const topY = 28;

  for (const draft of laneDrafts) {
    // Vertically center shorter lanes (like Downstream) for balanced poster aesthetics
    const verticalOffset = Math.round((maxContentH - draft.contentHeight) / 2);
    const baseX = cursorX + LANE_PAD_X;
    const baseY = topY + LANE_HEADER_H + verticalOffset;

    lanes.push({
      id: `lane-${draft.layer.code}`,
      layerCode: draft.layer.code,
      title: draft.layer.name,
      count: draft.count,
      x: cursorX,
      y: topY,
      width: draft.width,
      height: unifiedLaneH,
    });

    for (const seg of draft.relSegments) {
      segments.push({
        ...seg,
        x: baseX + seg.x,
        y: baseY + seg.y,
      });
    }

    for (const pos of draft.relPositions) {
      positions.set(pos.entityId, {
        ...pos,
        x: baseX + pos.x,
        y: baseY + pos.y,
      });
    }

    cursorX += draft.width + LANE_GAP_X;
  }

  return { lanes, segments, positions };
}
