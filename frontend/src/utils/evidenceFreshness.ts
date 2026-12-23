export type EvidenceFreshness = 'FRESH' | 'AGING' | 'STALE' | 'UNDATED';

export interface FreshnessMeta {
  label: string;
  className: string;
  tooltip: string;
}

export function getFreshnessMeta(
  freshness?: EvidenceFreshness | string | null,
  ageDays?: number | null,
): FreshnessMeta {
  switch (freshness) {
    case 'FRESH':
      return {
        label: ageDays != null ? `${ageDays}天内` : '新鲜',
        className: 'border-emerald-200/80 bg-emerald-50 text-emerald-700',
        tooltip: ageDays != null ? `发布于 ${ageDays} 天前（<90天，时效新鲜）` : '近 90 天内新鲜证据',
      };
    case 'AGING':
      return {
        label: ageDays != null ? `${ageDays}天 · 老化` : '90天+老化',
        className: 'border-amber-200/85 bg-amber-50 text-amber-800',
        tooltip:
          ageDays != null
            ? `发布于 ${ageDays} 天前（90–179天），建议结合最新季报或研报复核`
            : '超过 90 天，建议复核最新进展',
      };
    case 'STALE':
      return {
        label: ageDays != null ? `${ageDays}天 · 陈旧` : '180天+陈旧',
        className: 'border-rose-200/80 bg-rose-50/80 text-rose-700',
        tooltip:
          ageDays != null
            ? `发布于 ${ageDays} 天前（≥180天），已跨两个财报周期，建议补充近期实锤`
            : '超过 180 天陈旧证据，建议更新',
      };
    default:
      return {
        label: '未标日期',
        className: 'border-slate-200 bg-slate-100/90 text-slate-500',
        tooltip: '该证据未记录发布日期，无法自动评估时效衰减',
      };
  }
}

export interface PreStRiskMeta {
  label: string;
  badgeClass: string;
  summaryTone: string;
}

export function getPreStRiskMeta(riskLevel?: string | null): PreStRiskMeta {
  switch (riskLevel) {
    case 'HIGH':
      return {
        label: '高风险预警',
        badgeClass: 'border-red-200 bg-red-50 text-red-700',
        summaryTone: 'border-red-200/80 bg-red-50/50',
      };
    case 'MEDIUM':
      return {
        label: '中度关注',
        badgeClass: 'border-amber-200 bg-amber-50 text-amber-800',
        summaryTone: 'border-amber-200/80 bg-amber-50/40',
      };
    case 'LOW':
      return {
        label: '常规区间',
        badgeClass: 'border-emerald-200 bg-emerald-50 text-emerald-700',
        summaryTone: 'border-emerald-200/75 bg-emerald-50/35',
      };
    case 'NOT_APPLICABLE':
      return {
        label: '规则不适用',
        badgeClass: 'border-slate-200 bg-slate-100 text-slate-600',
        summaryTone: 'border-slate-200 bg-slate-50/60',
      };
    default:
      return {
        label: '数据不足',
        badgeClass: 'border-slate-200 bg-slate-100 text-slate-600',
        summaryTone: 'border-slate-200 bg-slate-50/60',
      };
  }
}
