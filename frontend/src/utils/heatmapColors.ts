import type { GraphNodeData, HeatmapMode } from '../types/graph';

export interface HeatmapLegendItem {
  label: string;
  bg: string;
  border: string;
}

export interface HeatmapModeMeta {
  mode: HeatmapMode;
  label: string;
  shortLabel: string;
  legend: HeatmapLegendItem[];
}

export const HEATMAP_MODES: HeatmapModeMeta[] = [
  {
    mode: 'STANDARD',
    label: '标准研报',
    shortLabel: '标准',
    legend: [],
  },
  {
    mode: 'PCT_CHG',
    label: '涨跌幅热力',
    shortLabel: '涨跌幅',
    legend: [
      { label: '≥ +5%', bg: '#FEE2E2', border: '#EF4444' },
      { label: '+1%~5%', bg: '#FEF2F2', border: '#FCA5A5' },
      { label: '平盘', bg: '#F8FAFC', border: '#CBD5E1' },
      { label: '-5%~-1%', bg: '#ECFDF5', border: '#6EE7B7' },
      { label: '≤ -5%', bg: '#D1FAE5', border: '#10B981' },
      { label: '缺值', bg: '#F1F5F9', border: '#CBD5E1' },
    ],
  },
  {
    mode: 'PE_VALUATION',
    label: 'PE 估值分位',
    shortLabel: 'PE估值',
    legend: [
      { label: '低估 (≤P30)', bg: '#ECFDF5', border: '#34D399' },
      { label: '中性 (P30-70)', bg: '#F8FAFC', border: '#CBD5E1' },
      { label: '偏高 (≥P70)', bg: '#FFFBEB', border: '#F59E0B' },
      { label: '极高 (≥P85)', bg: '#FEF2F2', border: '#F87171' },
      { label: '亏损/无PE', bg: '#F1F5F9', border: '#CBD5E1' },
    ],
  },
  {
    mode: 'FUND_FLOW',
    label: '主力资金流',
    shortLabel: '资金流',
    legend: [
      { label: '净流入 ≥0.5亿', bg: '#FEE2E2', border: '#EF4444' },
      { label: '小幅流入', bg: '#FEF2F2', border: '#FCA5A5' },
      { label: '小幅流出', bg: '#ECFDF5', border: '#6EE7B7' },
      { label: '净流出 ≥0.5亿', bg: '#D1FAE5', border: '#10B981' },
      { label: '暂无数据', bg: '#F1F5F9', border: '#CBD5E1' },
    ],
  },
  {
    mode: 'PURITY',
    label: '产业链纯度',
    shortLabel: '绑定纯度',
    legend: [
      { label: '核心高纯 (≥80)', bg: '#EFF6FF', border: '#3B82F6' },
      { label: '骨干绑定 (60-79)', bg: '#F0F9FF', border: '#38BDF8' },
      { label: '弹性关联 (<60)', bg: '#F8FAFC', border: '#CBD5E1' },
    ],
  },
];

export interface HeatmapVisual {
  active: boolean;
  cardBg: string | null;
  cardBorder: string | null;
  metricLabel: string;
  metricText: string;
  metricPillClass: string;
  isMissing: boolean;
}

const NEUTRAL_MISSING: Omit<HeatmapVisual, 'metricLabel' | 'metricText'> = {
  active: true,
  cardBg: '#F1F5F9',
  cardBorder: '#CBD5E1',
  metricPillClass: 'bg-slate-200/80 text-slate-500',
  isMissing: true,
};

export function getEntityHeatmapVisual(
  entity: GraphNodeData,
  mode: HeatmapMode,
): HeatmapVisual {
  if (mode === 'STANDARD' || entity.entity_type !== 'A_SHARE') {
    return {
      active: false,
      cardBg: null,
      cardBorder: null,
      metricLabel: '',
      metricText: '',
      metricPillClass: '',
      isMissing: false,
    };
  }

  if (mode === 'PCT_CHG') {
    const pct = entity.market?.pct_chg;
    if (pct === null || pct === undefined || Number.isNaN(pct)) {
      return { ...NEUTRAL_MISSING, metricLabel: '涨跌幅', metricText: '暂无行情' };
    }
    const text = `${pct > 0 ? '+' : ''}${pct.toFixed(2)}%`;
    if (pct >= 5) {
      return {
        active: true,
        cardBg: '#FEE2E2',
        cardBorder: '#EF4444',
        metricLabel: '涨跌幅',
        metricText: text,
        metricPillClass: 'bg-red-100 text-red-700',
        isMissing: false,
      };
    }
    if (pct >= 1) {
      return {
        active: true,
        cardBg: '#FEF2F2',
        cardBorder: '#FCA5A5',
        metricLabel: '涨跌幅',
        metricText: text,
        metricPillClass: 'bg-red-50 text-red-700',
        isMissing: false,
      };
    }
    if (pct > -1) {
      return {
        active: true,
        cardBg: '#F8FAFC',
        cardBorder: '#CBD5E1',
        metricLabel: '涨跌幅',
        metricText: text,
        metricPillClass: 'bg-slate-100 text-slate-600',
        isMissing: false,
      };
    }
    if (pct > -5) {
      return {
        active: true,
        cardBg: '#ECFDF5',
        cardBorder: '#6EE7B7',
        metricLabel: '涨跌幅',
        metricText: text,
        metricPillClass: 'bg-emerald-50 text-emerald-700',
        isMissing: false,
      };
    }
    return {
      active: true,
      cardBg: '#D1FAE5',
      cardBorder: '#10B981',
      metricLabel: '涨跌幅',
      metricText: text,
      metricPillClass: 'bg-emerald-100 text-emerald-800',
      isMissing: false,
    };
  }

  if (mode === 'PE_VALUATION') {
    const pe = entity.market?.pe_ttm;
    const pRank = entity.pe_percentile_in_segment;
    if (pe === null || pe === undefined || Number.isNaN(pe) || pe <= 0) {
      return { ...NEUTRAL_MISSING, metricLabel: 'PE估值', metricText: '亏损/无PE' };
    }
    const text = pRank !== null && pRank !== undefined ? `${pe.toFixed(1)}x · P${Math.round(pRank)}` : `${pe.toFixed(1)}x`;
    const highThreshold = pRank !== null && pRank !== undefined ? pRank >= 85 : pe >= 80;
    const warmThreshold = pRank !== null && pRank !== undefined ? pRank >= 70 : pe >= 50;
    const lowThreshold = pRank !== null && pRank !== undefined ? pRank <= 30 : pe <= 25;

    if (highThreshold) {
      return {
        active: true,
        cardBg: '#FEF2F2',
        cardBorder: '#F87171',
        metricLabel: 'PE估值',
        metricText: text,
        metricPillClass: 'bg-red-100/90 text-red-700',
        isMissing: false,
      };
    }
    if (warmThreshold) {
      return {
        active: true,
        cardBg: '#FFFBEB',
        cardBorder: '#F59E0B',
        metricLabel: 'PE估值',
        metricText: text,
        metricPillClass: 'bg-amber-100/90 text-amber-800',
        isMissing: false,
      };
    }
    if (lowThreshold) {
      return {
        active: true,
        cardBg: '#ECFDF5',
        cardBorder: '#34D399',
        metricLabel: 'PE估值',
        metricText: text,
        metricPillClass: 'bg-emerald-100/80 text-emerald-800',
        isMissing: false,
      };
    }
    return {
      active: true,
      cardBg: '#F8FAFC',
      cardBorder: '#CBD5E1',
      metricLabel: 'PE估值',
      metricText: text,
      metricPillClass: 'bg-slate-100 text-slate-700',
      isMissing: false,
    };
  }

  if (mode === 'FUND_FLOW') {
    const flow = entity.main_net_inflow_latest ?? entity.market?.main_net_inflow ?? null;
    if (flow === null || flow === undefined || Number.isNaN(flow)) {
      return { ...NEUTRAL_MISSING, metricLabel: '主力净流', metricText: '暂无资金流' };
    }
    const text = `${flow > 0 ? '+' : ''}${flow.toFixed(2)}亿`;
    if (flow >= 0.5) {
      return {
        active: true,
        cardBg: '#FEE2E2',
        cardBorder: '#EF4444',
        metricLabel: '主力净流',
        metricText: text,
        metricPillClass: 'bg-red-100 text-red-700',
        isMissing: false,
      };
    }
    if (flow > 0) {
      return {
        active: true,
        cardBg: '#FEF2F2',
        cardBorder: '#FCA5A5',
        metricLabel: '主力净流',
        metricText: text,
        metricPillClass: 'bg-red-50 text-red-700',
        isMissing: false,
      };
    }
    if (flow > -0.5) {
      return {
        active: true,
        cardBg: '#ECFDF5',
        cardBorder: '#6EE7B7',
        metricLabel: '主力净流',
        metricText: text,
        metricPillClass: 'bg-emerald-50 text-emerald-700',
        isMissing: false,
      };
    }
    return {
      active: true,
      cardBg: '#D1FAE5',
      cardBorder: '#10B981',
      metricLabel: '主力净流',
      metricText: text,
      metricPillClass: 'bg-emerald-100 text-emerald-800',
      isMissing: false,
    };
  }

  // PURITY mode
  const score = entity.purity_score ?? 50;
  const text = `纯度 ${score}`;
  if (score >= 80) {
    return {
      active: true,
      cardBg: '#EFF6FF',
      cardBorder: '#3B82F6',
      metricLabel: '绑定纯度',
      metricText: text,
      metricPillClass: 'bg-blue-100 text-blue-800',
      isMissing: false,
    };
  }
  if (score >= 60) {
    return {
      active: true,
      cardBg: '#F0F9FF',
      cardBorder: '#38BDF8',
      metricLabel: '绑定纯度',
      metricText: text,
      metricPillClass: 'bg-sky-100 text-sky-800',
      isMissing: false,
    };
  }
  return {
    active: true,
    cardBg: '#F8FAFC',
    cardBorder: '#CBD5E1',
    metricLabel: '绑定纯度',
    metricText: text,
    metricPillClass: 'bg-slate-100 text-slate-600',
    isMissing: false,
  };
}
