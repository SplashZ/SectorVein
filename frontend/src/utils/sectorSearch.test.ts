import { describe, expect, it } from 'vitest';
import type { CatalogSector } from '../types/graph';
import {
  clientQuickValidateQuery,
  getNeutralCategoryLabel,
  searchCatalogSectors,
} from './sectorSearch';

const SAMPLE_CATALOG: CatalogSector[] = [
  {
    id: 1,
    name: '网络安全',
    category: 'CONCEPT',
    is_hot: false,
    hot_rank: null,
    has_direct_code: false,
    stock_count: null,
    status: 'AVAILABLE',
    existing_theme_slug: null,
  },
  {
    id: 2,
    name: '液冷产业链',
    category: 'HOT',
    is_hot: true,
    hot_rank: 1,
    has_direct_code: true,
    stock_count: 42,
    status: 'AVAILABLE',
    existing_theme_slug: null,
  },
  {
    id: 3,
    name: '华为昇腾超节点',
    category: 'HOT',
    is_hot: true,
    hot_rank: 2,
    has_direct_code: true,
    stock_count: 58,
    status: 'AVAILABLE',
    existing_theme_slug: 'huawei-ascend',
  },
];

describe('sectorSearch & L1 client guard', () => {
  it('blocks gibberish, digits, and chitchat while allowing valid sectors', () => {
    expect(clientQuickValidateQuery('')).not.toBeNull();
    expect(clientQuickValidateQuery('a')).not.toBeNull();
    expect(clientQuickValidateQuery('123456')).not.toBeNull();
    expect(clientQuickValidateQuery('asdfgh')).not.toBeNull();
    expect(clientQuickValidateQuery('今天吃什么')).not.toBeNull();
    expect(clientQuickValidateQuery('网络安全吗？')).not.toBeNull();

    expect(clientQuickValidateQuery('网络安全')).toBeNull();
    expect(clientQuickValidateQuery('固态电池')).toBeNull();
    expect(clientQuickValidateQuery('AI PC')).toBeNull();
  });

  it('matches catalog sectors by Chinese text and pinyin initials', () => {
    const byPinyin = searchCatalogSectors(SAMPLE_CATALOG, 'wlaq');
    expect(byPinyin.length).toBe(1);
    expect(byPinyin[0].sector.name).toBe('网络安全');
    expect(byPinyin[0].matchedByPinyin).toBe(true);

    const byName = searchCatalogSectors(SAMPLE_CATALOG, '液冷');
    expect(byName[0].sector.name).toBe('液冷产业链');
  });

  it('renders strictly neutral category badges without exposing data vendors', () => {
    expect(getNeutralCategoryLabel(SAMPLE_CATALOG[0]).label).toBe('概念');
    expect(getNeutralCategoryLabel(SAMPLE_CATALOG[1]).label).toBe('热门');
    expect(getNeutralCategoryLabel(SAMPLE_CATALOG[2]).label).toBe('已生成');
  });
});
