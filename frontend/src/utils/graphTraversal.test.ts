import { describe, expect, it } from 'vitest';
import type { GraphEdgeData, GraphNodeData } from '../types/graph';
import { computeHighlightState, filterGraph } from './graphTraversal';

function makeNode(
  id: number,
  name: string,
  entityType: GraphNodeData['entity_type'],
  relationTier: GraphNodeData['relation_tier'],
  layerCode = 'midstream',
): GraphNodeData {
  return {
    entity_id: id,
    theme_entity_id: id * 10,
    entity_type: entityType,
    stock_code: entityType === 'A_SHARE' ? String(id).padStart(6, '0') : null,
    name,
    industry: '测试行业',
    layer_code: layerCode,
    sub_segment: '测试环节',
    relation_tier: relationTier,
    status_tier: relationTier === 'DIRECT' || relationTier === 'CORE' ? 'CORE_LEADER' : 'ELASTIC',
    segment_rank: 1,
    segment_total: 1,
    layer_total: 1,
    credibility: 'CONFIRMED',
    moat_tags: ['壁垒'],
    primary_product: '测试产品',
    products_count: 1,
    evidences_count: 1,
    jys_exaggerated_count: 0,
    pos_x: null,
    pos_y: null,
    market: null,
  };
}

const CORE_ID = 1;
const SAMPLE_NODES: GraphNodeData[] = [
  makeNode(1, '华为昇腾', 'CORE_ANCHOR', 'CORE', 'midstream'),
  makeNode(2, '华丰科技', 'A_SHARE', 'DIRECT', 'upstream'),
  makeNode(3, '深南电路', 'A_SHARE', 'DIRECT', 'upstream'),
  makeNode(4, '神州数码', 'A_SHARE', 'DIRECT', 'midstream'),
  makeNode(5, '华鲲振宇', 'UNLISTED', 'DIRECT', 'midstream'),
  makeNode(6, '四川长虹', 'A_SHARE', 'EQUITY', 'midstream'),
  makeNode(7, '川润股份', 'A_SHARE', 'INDIRECT', 'upstream'),
  makeNode(8, '科华数据', 'A_SHARE', 'DIRECT', 'downstream'),
];

const SAMPLE_EDGES: GraphEdgeData[] = [
  { id: 101, source_entity_id: 2, target_entity_id: 1, relation_type: 'DIRECT_SUPPLY', edge_label: '背板连接器', strength: 'CORE' },
  { id: 102, source_entity_id: 1, target_entity_id: 2, relation_type: 'EQUITY', edge_label: '哈勃持股', strength: 'NORMAL' },
  { id: 103, source_entity_id: 3, target_entity_id: 1, relation_type: 'DIRECT_SUPPLY', edge_label: '高速PCB', strength: 'CORE' },
  { id: 104, source_entity_id: 3, target_entity_id: 4, relation_type: 'INDIRECT_SUPPLY', edge_label: '主板PCB', strength: 'NORMAL' },
  { id: 105, source_entity_id: 1, target_entity_id: 4, relation_type: 'DIRECT_SUPPLY', edge_label: '昇腾部件', strength: 'CORE' },
  { id: 106, source_entity_id: 1, target_entity_id: 5, relation_type: 'DIRECT_SUPPLY', edge_label: '昇腾领先级', strength: 'CORE' },
  { id: 107, source_entity_id: 6, target_entity_id: 5, relation_type: 'EQUITY', edge_label: '参股2%', strength: 'CORE' },
  { id: 108, source_entity_id: 7, target_entity_id: 5, relation_type: 'INDIRECT_SUPPLY', edge_label: '液冷CDU', strength: 'NORMAL' },
  { id: 109, source_entity_id: 4, target_entity_id: 8, relation_type: 'ECOSYSTEM', edge_label: '整机部署', strength: 'NORMAL' },
];

describe('computeHighlightState', () => {
  it('highlights direct supplier <-> core anchor without bleeding into unrelated branches', () => {
    const res = computeHighlightState(2, SAMPLE_NODES, SAMPLE_EDGES, CORE_ID);
    expect([...res.highlightedNodeIds].sort()).toEqual([1, 2]);
    expect([...res.highlightedEdgeIds].sort()).toEqual([101, 102]);
    expect(res.corePaths).toEqual([[2, 1]]);
  });

  it('penetrates through unlisted relay for equity/indirect nodes (Changhong -> Huakun <- Ascend)', () => {
    const res = computeHighlightState(6, SAMPLE_NODES, SAMPLE_EDGES, CORE_ID);
    expect([...res.highlightedNodeIds].sort()).toEqual([1, 5, 6]);
    expect([...res.highlightedEdgeIds].sort()).toEqual([106, 107]);
    expect(res.corePaths).toContainEqual([6, 5, 1]);
  });

  it('traces bidirectional upstream + anchor + downstream for midstream OEM (Digital China)', () => {
    const res = computeHighlightState(4, SAMPLE_NODES, SAMPLE_EDGES, CORE_ID);
    expect([...res.highlightedNodeIds].sort()).toEqual([1, 3, 4, 8]);
    expect([...res.highlightedEdgeIds].sort()).toEqual([104, 105, 109]);
  });

  it('remains cycle-safe when graph contains a directed loop (A -> B -> A)', () => {
    const cyclicEdges: GraphEdgeData[] = [
      ...SAMPLE_EDGES,
      { id: 201, source_entity_id: 4, target_entity_id: 3, relation_type: 'ECOSYSTEM', edge_label: '测试环路', strength: 'NORMAL' },
    ];
    const res = computeHighlightState(4, SAMPLE_NODES, cyclicEdges, CORE_ID);
    expect(res.highlightedNodeIds.has(4)).toBe(true);
    expect(res.highlightedNodeIds.has(3)).toBe(true);
    expect(res.highlightedNodeIds.has(1)).toBe(true);
  });

  it('prunes dangling edges safely under DIRECT_ONLY and A_SHARE_ONLY filters', () => {
    const directOnly = filterGraph(SAMPLE_NODES, SAMPLE_EDGES, 'DIRECT_ONLY', CORE_ID);
    const directIds = new Set(directOnly.nodes.map((n) => n.entity_id));
    expect(directIds.has(6)).toBe(false);
    expect(directIds.has(7)).toBe(false);
    for (const edge of directOnly.edges) {
      expect(directIds.has(edge.source_entity_id)).toBe(true);
      expect(directIds.has(edge.target_entity_id)).toBe(true);
    }

    const aShareOnly = filterGraph(SAMPLE_NODES, SAMPLE_EDGES, 'A_SHARE_ONLY', CORE_ID);
    const aShareIds = new Set(aShareOnly.nodes.map((n) => n.entity_id));
    expect(aShareIds.has(1)).toBe(true); // Core anchor preserved
    expect(aShareIds.has(5)).toBe(false); // Unlisted relay hidden
    for (const edge of aShareOnly.edges) {
      expect(aShareIds.has(edge.source_entity_id)).toBe(true);
      expect(aShareIds.has(edge.target_entity_id)).toBe(true);
    }

    const coreOnly = filterGraph(SAMPLE_NODES, SAMPLE_EDGES, 'CORE_ONLY', CORE_ID);
    const coreOnlyIds = new Set(coreOnly.nodes.map((n) => n.entity_id));
    expect(coreOnlyIds.has(1)).toBe(true); // Core anchor preserved
    expect(coreOnlyIds.has(2)).toBe(true); // CORE_LEADER preserved
    expect(coreOnlyIds.has(6)).toBe(false); // ELASTIC filtered out
    expect(coreOnlyIds.has(5)).toBe(false); // Unlisted relay filtered out
    for (const edge of coreOnly.edges) {
      expect(coreOnlyIds.has(edge.source_entity_id)).toBe(true);
      expect(coreOnlyIds.has(edge.target_entity_id)).toBe(true);
    }
  });
});
