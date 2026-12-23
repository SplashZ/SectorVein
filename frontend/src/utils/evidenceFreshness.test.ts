import { describe, expect, it } from 'vitest';
import { getFreshnessMeta, getPreStRiskMeta } from './evidenceFreshness';

describe('evidenceFreshness', () => {
  it('maps freshness tiers to expected labels and styles', () => {
    expect(getFreshnessMeta('FRESH', 12).label).toBe('12天内');
    expect(getFreshnessMeta('AGING', 105).label).toContain('老化');
    expect(getFreshnessMeta('STALE', 210).label).toContain('陈旧');
    expect(getFreshnessMeta('UNDATED', null).label).toBe('未标日期');
  });

  it('maps Pre-ST risk levels cleanly including insufficient and N/A', () => {
    expect(getPreStRiskMeta('HIGH').label).toBe('高风险预警');
    expect(getPreStRiskMeta('MEDIUM').label).toBe('中度关注');
    expect(getPreStRiskMeta('LOW').label).toBe('常规区间');
    expect(getPreStRiskMeta('NOT_APPLICABLE').label).toBe('规则不适用');
    expect(getPreStRiskMeta('INSUFFICIENT_DATA').label).toBe('数据不足');
  });
});
