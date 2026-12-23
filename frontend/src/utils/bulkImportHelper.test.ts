import { describe, expect, it } from 'vitest';
import {
  buildCommitItems,
  getImportStatusBadge,
  isRowCommitEligible,
  previewItemsToEditableRows,
} from './bulkImportHelper';
import type { BulkImportPreviewItem } from '../types/graph';

const SAMPLE_ITEMS: BulkImportPreviewItem[] = [
  {
    row_index: 1,
    raw_code: '002463',
    raw_name: '沪电股份',
    stock_code: '002463',
    resolved_name: '沪电股份',
    industry: '元件',
    sub_segment: 'PCB·CCL·ABF载板',
    logic: '高速算力板',
    status: 'READY',
    candidates: [],
    note: '可入图',
    confidence: 'high',
    market: null,
  },
  {
    row_index: 2,
    raw_code: '000034',
    raw_name: '神州数码',
    stock_code: '000034',
    resolved_name: '神州数码',
    industry: null,
    sub_segment: null,
    logic: null,
    status: 'ALREADY_IN_THEME',
    candidates: [],
    note: '已在当前板块',
    confidence: 'high',
    market: null,
  },
  {
    row_index: 3,
    raw_code: null,
    raw_name: '歧义股',
    stock_code: null,
    resolved_name: '歧义股',
    industry: null,
    sub_segment: null,
    logic: null,
    status: 'AMBIGUOUS',
    candidates: [
      { stock_code: '600111', name: '北方稀土' },
      { stock_code: '002111', name: '威海广泰' },
    ],
    note: '多个匹配',
    confidence: 'low',
    market: null,
  },
];

describe('bulkImportHelper', () => {
  it('selects only READY rows by default and fills default segment', () => {
    const rows = previewItemsToEditableRows(SAMPLE_ITEMS, {
      layerCode: 'upstream',
      subSegment: '默认赛道',
      relationTier: 'DIRECT',
    });
    expect(rows).toHaveLength(3);
    expect(rows[0].selected).toBe(true);
    expect(rows[0].subSegment).toBe('PCB·CCL·ABF载板');
    expect(rows[1].selected).toBe(false);
    expect(rows[2].selected).toBe(false);
    expect(rows[2].subSegment).toBe('默认赛道');
  });

  it('builds deduplicated commit items only for eligible rows', () => {
    const rows = previewItemsToEditableRows(SAMPLE_ITEMS, {
      layerCode: 'upstream',
      subSegment: '默认赛道',
      relationTier: 'DIRECT',
    });
    // Resolve ambiguous row manually
    rows[2].stockCode = '600111';
    rows[2].name = '北方稀土';
    rows[2].selected = true;
    expect(isRowCommitEligible(rows[2])).toBe(true);

    const payload = buildCommitItems(rows);
    expect(payload.map((i) => i.stock_code)).toEqual(['002463', '600111']);
    expect(getImportStatusBadge('AMBIGUOUS').label).toBe('歧义待选');
  });
});
