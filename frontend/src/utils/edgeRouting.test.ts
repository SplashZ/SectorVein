import { describe, expect, it } from 'vitest';
import { buildSmoothCorridorPath, computeSmartEdgeRoute } from './edgeRouting';
import type { BandBox, PositionedEntity, SegmentBox } from './graphLayout';

function segmentIntersectsRect(
  a: { x: number; y: number },
  b: { x: number; y: number },
  rect: { x: number; y: number; width: number; height: number },
): boolean {
  const minX = Math.min(a.x, b.x);
  const maxX = Math.max(a.x, b.x);
  const minY = Math.min(a.y, b.y);
  const maxY = Math.max(a.y, b.y);
  // Strict interior check (margin 2px)
  return (
    maxX > rect.x + 2 &&
    minX < rect.x + rect.width - 2 &&
    maxY > rect.y + 2 &&
    minY < rect.y + rect.height - 2
  );
}

describe('edgeRouting obstacle avoidance', () => {
  const bands: BandBox[] = [
    { id: 'b-up', layerCode: 'upstream', title: '上游', count: 2, coreCount: 1, x: 0, y: 0, width: 1000, height: 320 },
    { id: 'b-mid', layerCode: 'midstream', title: '中游', count: 3, coreCount: 1, x: 0, y: 428, width: 1000, height: 240 },
    { id: 'b-down', layerCode: 'downstream', title: '下游', count: 2, coreCount: 1, x: 0, y: 776, width: 1000, height: 320 },
  ];

  const segments: SegmentBox[] = [
    {
      id: 'seg-up-1',
      segmentKey: 'upstream::连接器',
      layerCode: 'upstream',
      title: '连接器',
      totalCount: 2,
      visibleCount: 2,
      hiddenCount: 0,
      isExpanded: false,
      x: 40,
      y: 54,
      width: 288,
      height: 250,
    },
    {
      id: 'seg-mid-1',
      segmentKey: 'midstream::国资',
      layerCode: 'midstream',
      title: '国资',
      totalCount: 1,
      visibleCount: 1,
      hiddenCount: 0,
      isExpanded: false,
      x: 40,
      y: 482,
      width: 288,
      height: 160,
    },
    {
      id: 'seg-mid-2',
      segmentKey: 'midstream::民营',
      layerCode: 'midstream',
      title: '民营',
      totalCount: 1,
      visibleCount: 1,
      hiddenCount: 0,
      isExpanded: false,
      x: 362,
      y: 482,
      width: 288,
      height: 160,
    },
  ];

  const upTop: PositionedEntity = { entityId: 1, layerCode: 'upstream', x: 52, y: 92, width: 264, height: 114 };
  const upBot: PositionedEntity = { entityId: 2, layerCode: 'upstream', x: 52, y: 220, width: 264, height: 114 };
  const midCol1: PositionedEntity = { entityId: 3, layerCode: 'midstream', x: 52, y: 520, width: 264, height: 114 };
  const midCol2: PositionedEntity = { entityId: 4, layerCode: 'midstream', x: 374, y: 520, width: 264, height: 114 };
  const anchor: PositionedEntity = { entityId: 5, layerCode: 'midstream', x: 760, y: 514, width: 276, height: 126 };

  const positions = new Map<number, PositionedEntity>([
    [1, upTop],
    [2, upBot],
    [3, midCol1],
    [4, midCol2],
    [5, anchor],
  ]);

  it('routes top upstream card through the vertical segment gutter instead of cutting across lower cards', () => {
    const route = computeSmartEdgeRoute({
      srcPos: upTop,
      tgtPos: anchor,
      positions,
      segments,
      bands,
    });
    expect(route.sourceHandle).toBe('right-out');
    expect(route.targetHandle).toBe('top-in');
    expect(route.mode).toBe('corridor');

    const start = { x: upTop.x + upTop.width, y: upTop.y + upTop.height / 2 };
    const end = { x: anchor.x + anchor.width / 2, y: anchor.y };
    const poly = [start, ...route.waypoints, end];
    for (let i = 0; i < poly.length - 1; i++) {
      expect(segmentIntersectsRect(poly[i], poly[i + 1], upBot)).toBe(false);
    }

    const svg = buildSmoothCorridorPath(start, route.waypoints, end);
    expect(svg.startsWith('M ')).toBe(true);
    expect(svg).toContain('Q ');
  });

  it('routes midstream non-adjacent column over the intervening column instead of piercing it', () => {
    const route = computeSmartEdgeRoute({
      srcPos: midCol1,
      tgtPos: anchor,
      positions,
      segments,
      bands,
    });
    expect(route.mode).toBe('corridor');
    expect(route.sourceHandle).toBe('top-out');
    expect(route.targetHandle).toBe('top-in');

    const start = { x: midCol1.x + midCol1.width / 2, y: midCol1.y };
    const end = { x: anchor.x + anchor.width / 2, y: anchor.y };
    const poly = [start, ...route.waypoints, end];
    for (let i = 0; i < poly.length - 1; i++) {
      expect(segmentIntersectsRect(poly[i], poly[i + 1], midCol2)).toBe(false);
    }
  });

  it('uses crisp direct horizontal bezier when two midstream columns are directly adjacent', () => {
    const route = computeSmartEdgeRoute({
      srcPos: midCol2,
      tgtPos: anchor,
      positions,
      segments,
      bands,
    });
    expect(route.mode).toBe('direct-bezier');
    expect(route.sourceHandle).toBe('right-out');
    expect(route.targetHandle).toBe('left-in');
  });
});
