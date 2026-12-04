import { describe, expect, it } from 'vitest';
import type { GraphNodeData } from '../types/graph';
import { getPinyinInitials, searchEntities } from './searchMatch';

function makeStock(id: number, code: string, name: string, subSegment = '测试赛道'): GraphNodeData {
  return {
    entity_id: id,
    theme_entity_id: id * 10,
    entity_type: 'A_SHARE',
    stock_code: code,
    name,
    industry: '电子',
    layer_code: 'upstream',
    sub_segment: subSegment,
    relation_tier: 'DIRECT',
    status_tier: 'KEY_PLAYER',
    segment_rank: 1,
    segment_total: 1,
    layer_total: 1,
    credibility: 'CONFIRMED',
    moat_tags: ['壁垒'],
    primary_product: '产品',
    products_count: 1,
    evidences_count: 1,
    jys_exaggerated_count: 0,
    pos_x: null,
    pos_y: null,
    market: null,
  };
}

const STOCKS: GraphNodeData[] = [
  makeStock(1, '000034', '神州数码', '昇腾整机OEM'),
  makeStock(2, '002916', '深南电路', '高频高速PCB'),
  makeStock(3, '600839', '四川长虹', '股权与整机关联'),
  makeStock(4, '688629', '华丰科技', '高速连接器'),
  makeStock(5, '002230', '科大讯飞', '昇腾应用软件'),
  makeStock(6, '002272', '川润股份', '散热/液冷'),
  makeStock(7, '300308', '中际旭创', '光通信'),
];

describe('searchEntities pinyin initial progressive matching', () => {
  it('matches single-letter initial "z" then narrows progressively on "zj"', () => {
    const r1 = searchEntities(STOCKS, 'z');
    expect(r1.map((m) => m.node.name)).toEqual(['中际旭创']);
    expect(r1[0].matchedByPinyin).toBe(true);

    const r2 = searchEntities(STOCKS, 'zj');
    expect(r2.map((m) => m.node.name)).toEqual(['中际旭创']);
    expect(r2[0].pinyinInitials).toBe('ZJXC');
  });

  it('lists all "s"-initial stocks on "s" and narrows to 神州数码 on "sz" and 四川长虹 on "sc"', () => {
    const sRes = searchEntities(STOCKS, 's');
    expect(sRes.map((m) => m.node.name).sort()).toEqual(['四川长虹', '深南电路', '神州数码'].sort());

    const szRes = searchEntities(STOCKS, 'sz');
    expect(szRes.map((m) => m.node.name)).toEqual(['神州数码']);

    const scchRes = searchEntities(STOCKS, 'scch');
    expect(scchRes.map((m) => m.node.name)).toEqual(['四川长虹']);
  });

  it('handles polyphone initials and preserves stock code, Chinese name, and segment matching', () => {
    const initials = getPinyinInitials('四川长虹');
    expect(initials.variants).toContain('scch');

    expect(searchEntities(STOCKS, '688629').map((m) => m.node.name)).toEqual(['华丰科技']);
    expect(searchEntities(STOCKS, 'kdxf').map((m) => m.node.name)).toEqual(['科大讯飞']);
    expect(searchEntities(STOCKS, '液冷').map((m) => m.node.name)).toEqual(['川润股份']);
    expect(searchEntities(STOCKS, 'PCB').map((m) => m.node.name)).toEqual(['深南电路']);
  });
});
