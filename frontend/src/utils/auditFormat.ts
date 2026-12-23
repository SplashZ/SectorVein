import type { AuditFinding, ReportAuditResult } from '../types/graph';

export function getAuditStatusStyle(status: ReportAuditResult['status']): {
  label: string;
  bannerClass: string;
  badgeClass: string;
} {
  if (status === 'FAIL') {
    return {
      label: '拦截 (FAIL)',
      bannerClass: 'border-red-200 bg-red-50/90 text-red-800',
      badgeClass: 'border-red-200 bg-red-100 text-red-800',
    };
  }
  if (status === 'WARN') {
    return {
      label: '警示 (WARN)',
      bannerClass: 'border-amber-200 bg-amber-50/90 text-amber-900',
      badgeClass: 'border-amber-200 bg-amber-100 text-amber-900',
    };
  }
  return {
    label: '通过 (PASS)',
    bannerClass: 'border-emerald-200 bg-emerald-50/85 text-emerald-800',
    badgeClass: 'border-emerald-200 bg-emerald-100 text-emerald-800',
  };
}

export function getFindingCategoryLabel(category: AuditFinding['category']): string {
  switch (category) {
    case 'NUMERIC':
      return '数值核验';
    case 'CONSISTENCY':
      return '口径一致';
    case 'PLACEHOLDER':
      return '占位拦截';
    case 'MARKET_SHARE':
      return '份额复核';
  }
}
