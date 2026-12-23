import { describe, expect, it } from 'vitest';
import { getAuditStatusStyle, getFindingCategoryLabel } from './auditFormat';

describe('auditFormat', () => {
  it('maps PASS/WARN/FAIL status styles and category labels cleanly', () => {
    expect(getAuditStatusStyle('PASS').label).toContain('PASS');
    expect(getAuditStatusStyle('WARN').bannerClass).toContain('amber');
    expect(getAuditStatusStyle('FAIL').bannerClass).toContain('red');
    expect(getFindingCategoryLabel('NUMERIC')).toBe('数值核验');
    expect(getFindingCategoryLabel('PLACEHOLDER')).toBe('占位拦截');
    expect(getFindingCategoryLabel('MARKET_SHARE')).toBe('份额复核');
  });
});
