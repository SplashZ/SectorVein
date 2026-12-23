import { describe, expect, it } from 'vitest';
import type { GraphNodeData } from '../types/graph';
import { getEntityHeatmapVisual, HEATMAP_MODES } from './heatmapColors';

function makeNode(overrides: Partial<GraphNodeData> = {}): GraphNodeData {
  return {
    entity_id: 1,
    theme_entity_id: 1,
    entity_type: 'A_SHARE',
    stock_code: '000034',
    name: '神州数码',
    industry: '计算机',
    layer_code: 'midstream',
    sub_segment: '昇腾整机OEM',
    relation_tier: 'DIRECT',
    status_tier: 'CORE_LEADER',
    segment_rank: 1,
    segment_total: 4,
    layer_total: 12,
    credibility: 'CONFIRMED',
    moat_tags: ['核心整机伙伴'],
    primary_product: '昇腾AI服务器',
    products_count: 1,
    evidences_count: 2,
    jys_exaggerated_count: 0,
    pos_x: null,
    pos_y: null,
    pe_percentile_in_segment: 25,
    purity_score: 96,
    main_net_inflow_latest: 1.25,
    market: {
      trade_date: '2026-12-23',
      close_price: 22.5,
      pct_chg: 6.12,
      total_mv: 230,
      pe_ttm: 24.5,
      pb: 2.1,
      data_source: 'tencent_qt',
      updated_at: null,
    },
    ...overrides,
  };
}

describe('heatmapColors', () => {
  it('maps all 5 heatmap modes cleanly and degrades missing metrics to neutral gray', () => {
    expect(HEATMAP_MODES).toHaveLength(5);
    const node = makeNode();

    expect(getEntityHeatmapVisual(node, 'STANDARD').active).toBe(false);

    const up = getEntityHeatmapVisual(node, 'PCT_CHG');
    expect(up.active).toBe(true);
    expect(up.cardBg).toBe('#FEE2E2');
    expect(up.metricText).toBe('+6.12%');

    const peLow = getEntityHeatmapVisual(node, 'PE_VALUATION');
    expect(peLow.cardBg).toBe('#ECFDF5');
    expect(peLow.metricText).toContain('P25');

    const flowIn = getEntityHeatmapVisual(node, 'FUND_FLOW');
    expect(flowIn.cardBg).toBe('#FEE2E2');
    expect(flowIn.metricText).toBe('+1.25亿');

    const purity = getEntityHeatmapVisual(node, 'PURITY');
    expect(purity.cardBg).toBe('#EFF6FF');
    expect(purity.metricText).toBe('纯度 96');

    const missing = makeNode({ market: null, pe_percentile_in_segment: null, main_net_inflow_latest: null });
    expect(getEntityHeatmapVisual(missing, 'PCT_CHG').isMissing).toBe(true);
    expect(getEntityHeatmapVisual(missing, 'PE_VALUATION').cardBg).toBe('#F1F5F9');
    expect(getEntityHeatmapVisual(missing, 'FUND_FLOW').isMissing).toBe(true);
  });
});
