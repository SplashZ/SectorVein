import type { GraphNodeData, StatusTier, ThemeLayer } from '../types/graph';

export const MAX_VISIBLE_PER_SEGMENT = 3;

export const CARD_WIDTH = 264;
export const CORE_ANCHOR_SIZE = { width: 276, height: 126 } as const;
export const RELAY_SIZE = { width: 264, height: 92 } as const;

export function getCardDimensions(node: GraphNodeData): { width: number; height: number } {
  if (node.entity_type === 'CORE_ANCHOR') return CORE_ANCHOR_SIZE;
  if (node.entity_type === 'UNLISTED') return RELAY_SIZE;
  if (node.status_tier === 'CORE_LEADER') return { width: CARD_WIDTH, height: 122 };
  if (node.status_tier === 'ELASTIC') return { width: CARD_WIDTH, height: 106 };
  return { width: CARD_WIDTH, height: 114 };
}

export interface SegmentBox {
  id: string;
  segmentKey: string;
  layerCode: string;
  title: string;
  totalCount: number;
  visibleCount: number;
  hiddenCount: number;
  isExpanded: boolean;
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface BandBox {
  id: string;
  layerCode: string;
  title: string;
  count: number;
  coreCount: number;
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface PositionedEntity {
  entityId: number;
  layerCode: string;
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface WidescreenLayoutResult {
  bands: BandBox[];
  segments: SegmentBox[];
  positions: Map<number, PositionedEntity>;
  visibleEntityIds: Set<number>;
}

const STATUS_RANK: Record<StatusTier, number> = {
  CORE_LEADER: 0,
  KEY_PLAYER: 1,
  ELASTIC: 2,
};

const BAND_HEADER_H = 62;
const BAND_PAD_X = 28;
const BAND_PAD_BOTTOM = 24;
const BAND_GAP_Y = 108;

const SEG_HEADER_H = 38;
const SEG_PAD_X = 12;
const SEG_PAD_BOTTOM = 12;
const SEG_FOOTER_TOGGLE_H = 34;
const SEG_GAP_X = 34;
const MID_RIGHT_GAP_X = 124;
const CARD_GAP_Y = 14;
const MID_ANCHOR_GAP_X = 136;

export function makeSegmentKey(layerCode: string, subSegment: string): string {
  return `${layerCode}::${subSegment}`;
}

function sortByStatus(items: GraphNodeData[]): GraphNodeData[] {
  return [...items].sort((a, b) => {
    const wa = STATUS_RANK[a.status_tier] ?? 9;
    const wb = STATUS_RANK[b.status_tier] ?? 9;
    if (wa !== wb) return wa - wb;
    if (a.segment_rank !== b.segment_rank) return a.segment_rank - b.segment_rank;
    return a.entity_id - b.entity_id;
  });
}

function groupBySegment(nodes: GraphNodeData[]): Array<{ segment: string; items: GraphNodeData[] }> {
  const map = new Map<string, GraphNodeData[]>();
  for (const node of nodes) {
    const list = map.get(node.sub_segment) ?? [];
    list.push(node);
    map.set(node.sub_segment, list);
  }
  return Array.from(map.entries()).map(([segment, items]) => ({
    segment,
    items: sortByStatus(items),
  }));
}

interface BuiltSegmentColumn {
  box: SegmentBox;
  positions: PositionedEntity[];
  visibleIds: number[];
}

function buildSegmentColumn(
  layerCode: string,
  segment: string,
  items: GraphNodeData[],
  expandedSegments: Set<string>,
): BuiltSegmentColumn {
  const segmentKey = makeSegmentKey(layerCode, segment);
  const isExpanded = expandedSegments.has(segmentKey);
  const canCollapse = items.length > MAX_VISIBLE_PER_SEGMENT;
  const visibleItems = canCollapse && !isExpanded ? items.slice(0, MAX_VISIBLE_PER_SEGMENT) : items;
  const hiddenCount = items.length - visibleItems.length;

  const colW = CARD_WIDTH + SEG_PAD_X * 2;
  const positions: PositionedEntity[] = [];

  let cursorY = SEG_HEADER_H;
  visibleItems.forEach((item, idx) => {
    const dims = getCardDimensions(item);
    positions.push({
      entityId: item.entity_id,
      layerCode,
      x: SEG_PAD_X + Math.round((CARD_WIDTH - dims.width) / 2),
      y: cursorY,
      width: dims.width,
      height: dims.height,
    });
    cursorY += dims.height + (idx < visibleItems.length - 1 ? CARD_GAP_Y : 0);
  });

  const footerExtra = canCollapse ? SEG_FOOTER_TOGGLE_H : 0;
  const segH = cursorY + SEG_PAD_BOTTOM + footerExtra;

  return {
    box: {
      id: `seg-${layerCode}-${segment}`,
      segmentKey,
      layerCode,
      title: segment,
      totalCount: items.length,
      visibleCount: visibleItems.length,
      hiddenCount,
      isExpanded,
      x: 0,
      y: 0,
      width: colW,
      height: segH,
    },
    positions,
    visibleIds: visibleItems.map((i) => i.entity_id),
  };
}

/**
 * 16:9 Widescreen 3-Band Horizontal Layout Engine:
 * - Band 1 (Top): Upstream sub-segments aligned side-by-side horizontally.
 * - Band 2 (Middle): Core Anchor centered, flanked left by OEMs and right by Relays + Equity.
 * - Band 3 (Bottom): Downstream sub-segments aligned side-by-side horizontally.
 *
 * Guarantees 0 card overlaps, horizontal alignment across all 3 shelves, and Top-3 collapse per segment.
 */
export function computeWidescreenBandLayout(
  layers: ThemeLayer[],
  nodes: GraphNodeData[],
  expandedSegments: Set<string> = new Set(),
): WidescreenLayoutResult {
  const bands: BandBox[] = [];
  const segments: SegmentBox[] = [];
  const positions = new Map<number, PositionedEntity>();
  const visibleEntityIds = new Set<number>();

  const sortedLayers = [...layers].sort((a, b) => a.sort_order - b.sort_order);
  const nodesByLayer = new Map<string, GraphNodeData[]>();
  for (const node of nodes) {
    const list = nodesByLayer.get(node.layer_code) ?? [];
    list.push(node);
    nodesByLayer.set(node.layer_code, list);
  }

  interface BandDraft {
    layer: ThemeLayer;
    totalCount: number;
    coreCount: number;
    contentWidth: number;
    contentHeight: number;
    relSegments: SegmentBox[];
    relPositions: PositionedEntity[];
  }

  const drafts: BandDraft[] = [];

  for (const layer of sortedLayers) {
    const laneNodes = nodesByLayer.get(layer.code) ?? [];
    if (laneNodes.length === 0) {
      continue;
    }
    const anchorNodes = laneNodes.filter((n) => n.entity_type === 'CORE_ANCHOR');
    const otherNodes = laneNodes.filter((n) => n.entity_type !== 'CORE_ANCHOR');
    const coreCount = otherNodes.filter(
      (n) => n.entity_type === 'A_SHARE' && n.status_tier === 'CORE_LEADER',
    ).length;

    // Middle band with Core Anchor: symmetric wings around centerpiece
    if (anchorNodes.length > 0) {
      const anchor = anchorNodes[0];
      visibleEntityIds.add(anchor.entity_id);
      const groups = groupBySegment(otherNodes);

      // Left wing: Direct OEM/hardware partners; Right wing: Unlisted relays & Equity/indirect groups
      let leftGroups = groups.filter(
        (g) => !g.items.some((n) => n.entity_type === 'UNLISTED' || n.relation_tier === 'EQUITY'),
      );
      let rightGroups = groups
        .filter((g) => g.items.some((n) => n.entity_type === 'UNLISTED' || n.relation_tier === 'EQUITY'))
        .sort((a, b) => {
          const aRelay = a.items.some((n) => n.entity_type === 'UNLISTED') ? 0 : 1;
          const bRelay = b.items.some((n) => n.entity_type === 'UNLISTED') ? 0 : 1;
          return aRelay - bRelay;
        });

      // For generic sectors without unlisted/equity nodes, split wings symmetrically around Core Anchor
      if (rightGroups.length === 0 && leftGroups.length >= 2) {
        const half = Math.ceil(leftGroups.length / 2);
        rightGroups = leftGroups.slice(half);
        leftGroups = leftGroups.slice(0, half);
      }

      const leftCols = leftGroups.map((g) => buildSegmentColumn(layer.code, g.segment, g.items, expandedSegments));
      const rightCols = rightGroups.map((g) => buildSegmentColumn(layer.code, g.segment, g.items, expandedSegments));

      const allCols = [...leftCols, ...rightCols];
      const maxColH = Math.max(CORE_ANCHOR_SIZE.height, ...allCols.map((c) => c.box.height));

      const relSegments: SegmentBox[] = [];
      const relPositions: PositionedEntity[] = [];
      let cursorX = 0;

      // Place left wing columns
      for (const col of leftCols) {
        const yOffset = Math.round((maxColH - col.box.height) / 2);
        relSegments.push({ ...col.box, x: cursorX, y: yOffset });
        for (const p of col.positions) {
          relPositions.push({ ...p, x: cursorX + p.x, y: yOffset + p.y });
        }
        col.visibleIds.forEach((id) => visibleEntityIds.add(id));
        cursorX += col.box.width + SEG_GAP_X;
      }
      if (leftCols.length > 0) {
        cursorX = cursorX - SEG_GAP_X + MID_ANCHOR_GAP_X;
      }

      // Place Core Anchor centered vertically
      const anchorY = Math.round((maxColH - CORE_ANCHOR_SIZE.height) / 2);
      relPositions.push({
        entityId: anchor.entity_id,
        layerCode: layer.code,
        x: cursorX,
        y: anchorY,
        width: CORE_ANCHOR_SIZE.width,
        height: CORE_ANCHOR_SIZE.height,
      });
      cursorX += CORE_ANCHOR_SIZE.width;

      // Place right wing columns (Relay immediately next to Anchor, then Equity next to Relay!)
      if (rightCols.length > 0) {
        cursorX += MID_ANCHOR_GAP_X;
        rightCols.forEach((col, idx) => {
          const yOffset = Math.round((maxColH - col.box.height) / 2);
          relSegments.push({ ...col.box, x: cursorX, y: yOffset });
          for (const p of col.positions) {
            relPositions.push({ ...p, x: cursorX + p.x, y: yOffset + p.y });
          }
          col.visibleIds.forEach((id) => visibleEntityIds.add(id));
          cursorX += col.box.width + (idx < rightCols.length - 1 ? MID_RIGHT_GAP_X : 0);
        });
      }

      drafts.push({
        layer,
        totalCount: laneNodes.length,
        coreCount,
        contentWidth: cursorX,
        contentHeight: maxColH,
        relSegments,
        relPositions,
      });
    } else {
      // Upstream or Downstream horizontal row of sub-segment columns
      const groups = groupBySegment(otherNodes);
      // Put segments containing CORE_LEADER near the center/front; for upstream keep liquid cooling/indirect on right wing to align above Huakun relay!
      const orderedGroups = [...groups].sort((a, b) => {
        const aIndirect = a.items.every((n) => n.relation_tier === 'INDIRECT') ? 1 : 0;
        const bIndirect = b.items.every((n) => n.relation_tier === 'INDIRECT') ? 1 : 0;
        if (aIndirect !== bIndirect) return aIndirect - bIndirect;
        const aLead = a.items.some((n) => n.status_tier === 'CORE_LEADER') ? 0 : 1;
        const bLead = b.items.some((n) => n.status_tier === 'CORE_LEADER') ? 0 : 1;
        return aLead - bLead;
      });

      const cols = orderedGroups.map((g) => buildSegmentColumn(layer.code, g.segment, g.items, expandedSegments));
      const maxColH = Math.max(110, ...cols.map((c) => c.box.height));

      const relSegments: SegmentBox[] = [];
      const relPositions: PositionedEntity[] = [];
      let cursorX = 0;

      cols.forEach((col, idx) => {
        relSegments.push({ ...col.box, x: cursorX, y: 0, height: maxColH });
        for (const p of col.positions) {
          relPositions.push({ ...p, x: cursorX + p.x, y: p.y });
        }
        col.visibleIds.forEach((id) => visibleEntityIds.add(id));
        cursorX += col.box.width + (idx < cols.length - 1 ? SEG_GAP_X : 0);
      });

      drafts.push({
        layer,
        totalCount: laneNodes.length,
        coreCount,
        contentWidth: Math.max(cursorX, 260),
        contentHeight: maxColH,
        relSegments,
        relPositions,
      });
    }
  }

  const unifiedBandWidth = Math.max(...drafts.map((d) => d.contentWidth), 960) + BAND_PAD_X * 2;
  const startX = 32;
  let cursorY = 24;

  for (const draft of drafts) {
    const bandHeight = BAND_HEADER_H + draft.contentHeight + BAND_PAD_BOTTOM;
    // Horizontally center content inside the unified band width
    const innerOffsetX = startX + Math.round((unifiedBandWidth - draft.contentWidth) / 2);
    const innerOffsetY = cursorY + BAND_HEADER_H;

    bands.push({
      id: `band-${draft.layer.code}`,
      layerCode: draft.layer.code,
      title: draft.layer.name,
      count: draft.totalCount,
      coreCount: draft.coreCount,
      x: startX,
      y: cursorY,
      width: unifiedBandWidth,
      height: bandHeight,
    });

    for (const seg of draft.relSegments) {
      segments.push({
        ...seg,
        x: innerOffsetX + seg.x,
        y: innerOffsetY + seg.y,
      });
    }

    for (const pos of draft.relPositions) {
      positions.set(pos.entityId, {
        ...pos,
        x: innerOffsetX + pos.x,
        y: innerOffsetY + pos.y,
      });
    }

    cursorY += bandHeight + BAND_GAP_Y;
  }

  return { bands, segments, positions, visibleEntityIds };
}
