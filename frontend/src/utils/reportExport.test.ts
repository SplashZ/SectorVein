import { describe, expect, it } from 'vitest';
import type { EntityDetail, ThemeCompsResponse } from '../types/graph';
import { buildCompsCsv, buildCompsMarkdownTable, buildEntityMarkdownReport } from './reportExport';

function makeDetail(overrides: Partial<EntityDetail> = {}): EntityDetail {
  return {
    entity_id: 1,
    theme_entity_id: 1,
    entity_type: 'A_SHARE',
    stock_code: '002837',
    name: '英维克',
    industry: '液冷散热',
    layer_code: 'upstream',
    layer_name: '上游：核心芯片与硬件零部件',
    sub_segment: '散热/液冷',
    relation_tier: 'DIRECT',
    status_tier: 'CORE_LEADER',
    segment_rank: 1,
    segment_total: 8,
    layer_total: 29,
    credibility: 'CONFIRMED',
    moat_tags: ['全链条液冷'],
    tech_barrier_md: '国内稀缺全链条液冷平台供应商。',
    revenue_exposure: '',
    jys_logic: null,
    jys_exaggerated_count: 0,
    updated_at: null,
    market: {
      trade_date: '2026-12-23',
      close_price: 42.5,
      pct_chg: 2.35,
      total_mv: 398,
      pe_ttm: null,
      pb: 8.5,
      data_source: 'tencent_qt',
      updated_at: null,
    },
    products: [],
    evidences: [],
    neighbors: [],
    financials_quarterly: [],
    financials_annual: [],
    ...overrides,
  };
}

describe('reportExport', () => {
  it('omits empty sections cleanly and never prints null/NaN in Markdown export', () => {
    const md = buildEntityMarkdownReport(makeDetail(), '华为昇腾产业链');
    expect(md).toContain('# 英维克 (002837)');
    expect(md).toContain('—（亏损/暂无）');
    expect(md).not.toContain('## 二、供应产品');
    expect(md).not.toContain('## 四、近期财务表现');
    expect(md).not.toContain('## 五、可溯源研究证据');
    expect(md).not.toContain('null');
    expect(md).not.toContain('NaN');
  });

  it('builds institutional Comps Markdown and BOM-prefixed CSV with excluded disclosures', () => {
    const comps: ThemeCompsResponse = {
      theme_slug: 'huawei-ascend',
      theme_name: '华为昇腾产业链',
      slice_label: '华为昇腾产业链 · 昇腾整机OEM',
      sub_segment: '昇腾整机OEM',
      layer_code: null,
      available_segments: ['昇腾整机OEM'],
      peer_count: 2,
      metrics_summary: [
        { metric: 'pe_ttm', label: 'PE (TTM)', unit: 'x', valid_count: 1, min: 35, p25: 35, median: 35, p75: 35, max: 35, mean: 35 },
      ],
      peers: [
        {
          entity_id: 1,
          stock_code: '000034',
          name: '神州数码',
          industry: '计算机',
          layer_code: 'midstream',
          sub_segment: '昇腾整机OEM',
          status_tier: 'CORE_LEADER',
          relation_tier: 'DIRECT',
          credibility: 'CONFIRMED',
          purity_score: 96,
          close_price: 22.24,
          pct_chg: -3.01,
          total_mv: 226.12,
          pe_ttm: 35.7,
          pb: 1.9,
          turnover_rate: 6.1,
          revenue_yoy: 12.5,
          net_profit_yoy: 18.2,
          gross_margin: 4.5,
          roe: 11.2,
          rd_ratio: 0.4,
          report_period: '2026Q3',
          pe_vs_median_pct: 2.0,
          pe_percentile: 50.0,
          pb_vs_median_pct: 0.0,
        },
      ],
      excluded_peers: [
        { entity_id: 2, stock_code: '002261', name: '拓维信息', metric: 'pe_ttm', metric_label: 'PE (TTM)', raw_value: null, reason: '负分母已剔除' },
      ],
      low_sample_warnings: ['PE (TTM) 有效样本仅 1 家（< 3 家）'],
      omitted_metrics: [],
      generated_at: '2026-12-24T00:00:00Z',
    };

    const md = buildCompsMarkdownTable(comps);
    expect(md).toContain('中位数 Median');
    expect(md).toContain('负分母已剔除');
    expect(md).toContain('< 3 家');

    const csv = buildCompsCsv(comps);
    expect(csv.startsWith('\uFEFF')).toBe(true);
    expect(csv).toContain('=""000034""');
  });
});
