import { describe, expect, it } from 'vitest';
import type { FinancialReport } from '../types/graph';
import {
  buildFinancialChartOption,
  formatMultiple,
  formatPercent,
  formatSyncTimestamp,
  formatYuanYi,
  getAshareDeltaClass,
} from './financialFormat';

const SAMPLE_REPORTS: FinancialReport[] = [
  {
    id: 1,
    report_period: '2025Q4',
    period_type: 'QUARTER',
    revenue: 413.86,
    revenue_yoy: 12.16,
    net_profit: -1.47,
    net_profit_yoy: -30.52,
    gross_margin: 3.4,
    net_margin: -0.35,
    rd_ratio: 0.25,
    roe: null,
    manual_override: false,
    data_source: 'akshare_em',
    updated_at: null,
  },
  {
    id: 2,
    report_period: '2026Q3',
    period_type: 'QUARTER',
    revenue: 498.07,
    revenue_yoy: 33.57,
    net_profit: 2.84,
    net_profit_yoy: 16.41,
    gross_margin: 3.23,
    net_margin: 0.6,
    rd_ratio: 0.2,
    roe: 6.85,
    manual_override: true,
    data_source: 'manual',
    updated_at: null,
  },
];

describe('financialFormat utilities', () => {
  it('formats numbers cleanly and turns null/NaN/non-positive multiples into em-dash', () => {
    expect(formatYuanYi(498.07)).toBe('498.07亿');
    expect(formatYuanYi(-1.47)).toBe('-1.47亿');
    expect(formatYuanYi(null)).toBe('—');
    expect(formatPercent(33.57, true)).toBe('+33.57%');
    expect(formatPercent(-1.13, true)).toBe('-1.13%');
    expect(formatPercent(null)).toBe('—');
    expect(formatMultiple(45.75)).toBe('45.8x');
    expect(formatMultiple(-12.4)).toBe('—');
    expect(formatMultiple(null)).toBe('—');
    expect(getAshareDeltaClass(2.5)).toBe('text-ashare-up');
    expect(getAshareDeltaClass(-1.2)).toBe('text-ashare-down');
    expect(getAshareDeltaClass(null)).toBe('text-slate-500');
    // Naive UTC ISO string from SQLite parses identically to explicit Z string
    expect(formatSyncTimestamp('2026-12-04T03:36:12')).toBe(
      formatSyncTimestamp('2026-12-04T03:36:12Z'),
    );
  });

  it('builds decluttered ECharts option with soft green downward bars for negative net profit', () => {
    const option = buildFinancialChartOption(SAMPLE_REPORTS);
    const grid = option.grid as { show?: boolean };
    expect(grid.show).toBe(false);

    const xAxis = option.xAxis as { data: string[]; splitLine: { show: boolean } };
    expect(xAxis.data).toEqual(['2025Q4', '2026Q3']);
    expect(xAxis.splitLine.show).toBe(false);

    const yAxis = option.yAxis as {
      splitNumber: number;
      axisLine: { show: boolean };
      axisTick: { show: boolean };
    };
    expect(yAxis.splitNumber).toBe(3);
    expect(yAxis.axisLine.show).toBe(false);
    expect(yAxis.axisTick.show).toBe(false);

    const series = option.series as Array<{
      name: string;
      data: Array<{ value: number | null; itemStyle: { color: string; borderRadius: number[] } }>;
    }>;
    expect(series).toHaveLength(2);
    // Negative net profit bar renders soft green (#10B981) with bottom rounded corners
    expect(series[1].data[0].value).toBe(-1.47);
    expect(series[1].data[0].itemStyle.color).toBe('#10B981');
    expect(series[1].data[0].itemStyle.borderRadius).toEqual([0, 0, 4, 4]);
    // Positive net profit bar renders cyan-blue (#0EA5E9) with top rounded corners
    expect(series[1].data[1].value).toBe(2.84);
    expect(series[1].data[1].itemStyle.color).toBe('#0EA5E9');
    expect(series[1].data[1].itemStyle.borderRadius).toEqual([4, 4, 0, 0]);
  });
});
