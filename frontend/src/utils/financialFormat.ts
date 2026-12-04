import type { EChartsCoreOption } from 'echarts/core';
import type { FinancialReport } from '../types/graph';

export function formatYuanYi(val: number | null | undefined, digits = 2): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '—';
  return `${val.toFixed(digits)}亿`;
}

export function formatPrice(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '—';
  return val.toFixed(2);
}

export function formatPercent(val: number | null | undefined, signed = false, digits = 2): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '—';
  const sign = signed && val > 0 ? '+' : '';
  return `${sign}${val.toFixed(digits)}%`;
}

export function formatMultiple(val: number | null | undefined, suffix = 'x'): string {
  if (val === null || val === undefined || Number.isNaN(val) || val <= 0) return '—';
  return `${val.toFixed(1)}${suffix}`;
}

export function getAshareDeltaClass(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val) || val === 0) {
    return 'text-slate-500';
  }
  return val > 0 ? 'text-ashare-up' : 'text-ashare-down';
}

export function getAsharePillClass(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) {
    return 'bg-slate-100 text-slate-400';
  }
  if (val > 0) return 'bg-ashare-upBg text-ashare-up';
  if (val < 0) return 'bg-ashare-downBg text-ashare-down';
  return 'bg-slate-100 text-slate-600';
}

export function formatSyncTimestamp(iso: string | null | undefined): string {
  if (!iso) return '尚未同步';
  // SQLite stores UTC timestamps without trailing 'Z'; treat naive ISO strings as UTC
  const hasTz = /[zZ]$|[+-]\d{2}:?\d{2}$/.test(iso);
  const normalized = hasTz ? iso : `${iso}Z`;
  const d = new Date(normalized);
  if (Number.isNaN(d.getTime())) return iso.slice(0, 16);
  const mm = String(d.getMonth() + 1).padStart(2, '0');
  const dd = String(d.getDate()).padStart(2, '0');
  const hh = String(d.getHours()).padStart(2, '0');
  const mi = String(d.getMinutes()).padStart(2, '0');
  return `${mm}-${dd} ${hh}:${mi}`;
}

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

/**
 * Build a decluttered editorial ECharts bar option matching docs/DESIGN_SYSTEM.md Section 3.5:
 * - No outer border, no vertical gridlines, 3 subtle #F1F5F9 horizontal dashed lines
 * - Hidden Y axis line & ticks, 11px #94A3B8 labels
 * - Revenue bar: #3B82F6 rounded [4,4,0,0]
 * - Net profit bar: #0EA5E9 rounded [4,4,0,0] (>=0) or soft emerald #10B981 rounded [0,0,4,4] (<0)
 */
export function buildFinancialChartOption(reports: FinancialReport[]): EChartsCoreOption {
  const categories = reports.map((r) => r.report_period);
  const revenueData = reports.map((r) => ({
    value: r.revenue,
    itemStyle: {
      color: '#3B82F6',
      borderRadius: [4, 4, 0, 0],
    },
  }));

  const netProfitData = reports.map((r) => {
    const val = r.net_profit;
    const isNeg = val !== null && val < 0;
    return {
      value: val,
      itemStyle: {
        color: isNeg ? '#10B981' : '#0EA5E9',
        borderRadius: isNeg ? [0, 0, 4, 4] : [4, 4, 0, 0],
      },
    };
  });

  return {
    animationDuration: 360,
    animationEasing: 'cubicOut',
    grid: {
      top: 16,
      right: 10,
      bottom: 24,
      left: 8,
      containLabel: true,
      show: false,
    },
    tooltip: {
      trigger: 'axis',
      axisPointer: {
        type: 'shadow',
        shadowStyle: { color: 'rgba(148, 163, 184, 0.09)' },
      },
      backgroundColor: '#FFFFFF',
      borderColor: '#E2E8F0',
      borderWidth: 1,
      padding: [10, 12],
      textStyle: {
        color: '#0F172A',
        fontSize: 11,
        fontFamily: 'Inter, -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif',
      },
      extraCssText: 'box-shadow: 0 8px 24px rgba(15, 23, 42, 0.08); border-radius: 10px;',
      formatter: (params: unknown) => {
        const list = Array.isArray(params) ? params : [];
        const dataIndex = typeof list[0]?.dataIndex === 'number' ? list[0].dataIndex : -1;
        const rep = reports[dataIndex];
        if (!rep) return '';

        const revYoYColor =
          rep.revenue_yoy === null ? '#94A3B8' : rep.revenue_yoy > 0 ? '#DC2626' : rep.revenue_yoy < 0 ? '#059669' : '#64748B';
        const npYoYColor =
          rep.net_profit_yoy === null ? '#94A3B8' : rep.net_profit_yoy > 0 ? '#DC2626' : rep.net_profit_yoy < 0 ? '#059669' : '#64748B';
        const npDotColor = rep.net_profit !== null && rep.net_profit < 0 ? '#10B981' : '#0EA5E9';
        const lockBadge = rep.manual_override
          ? '<span style="margin-left:6px;padding:1px 5px;border-radius:4px;background:#FFFBEB;color:#B45309;font-size:10px;font-weight:600;">人工锁定</span>'
          : '';

        return [
          `<div style="min-width:176px;font-variant-numeric:tabular-nums;">`,
          `<div style="font-weight:700;color:#0F172A;margin-bottom:6px;display:flex;align-items:center;">${escapeHtml(rep.report_period)}${lockBadge}</div>`,
          `<div style="display:flex;justify-content:space-between;gap:14px;margin-bottom:4px;">`,
          `<span style="color:#475569;"><span style="display:inline-block;width:7px;height:7px;border-radius:2px;background:#3B82F6;margin-right:6px;"></span>营业收入</span>`,
          `<span style="font-weight:600;color:#0F172A;">${formatYuanYi(rep.revenue)} <span style="color:${revYoYColor};font-weight:500;">(${formatPercent(rep.revenue_yoy, true, 1)})</span></span>`,
          `</div>`,
          `<div style="display:flex;justify-content:space-between;gap:14px;margin-bottom:4px;">`,
          `<span style="color:#475569;"><span style="display:inline-block;width:7px;height:7px;border-radius:2px;background:${npDotColor};margin-right:6px;"></span>归母净利</span>`,
          `<span style="font-weight:600;color:#0F172A;">${formatYuanYi(rep.net_profit)} <span style="color:${npYoYColor};font-weight:500;">(${formatPercent(rep.net_profit_yoy, true, 1)})</span></span>`,
          `</div>`,
          `<div style="display:flex;justify-content:space-between;gap:14px;padding-top:4px;border-top:1px solid #F1F5F9;color:#64748B;font-size:10.5px;">`,
          `<span>毛利率 ${formatPercent(rep.gross_margin, false, 1)}</span>`,
          `<span>研发率 ${formatPercent(rep.rd_ratio, false, 1)}</span>`,
          `</div>`,
          `</div>`,
        ].join('');
      },
    },
    xAxis: {
      type: 'category',
      data: categories,
      axisLine: { show: true, lineStyle: { color: '#E2E8F0' } },
      axisTick: { show: false },
      splitLine: { show: false },
      axisLabel: {
        color: '#64748B',
        fontSize: 11,
        margin: 8,
      },
    },
    yAxis: {
      type: 'value',
      splitNumber: 3,
      axisLine: { show: false },
      axisTick: { show: false },
      splitLine: {
        show: true,
        lineStyle: {
          color: '#F1F5F9',
          type: 'dashed',
        },
      },
      axisLabel: {
        color: '#94A3B8',
        fontSize: 11,
        formatter: (value: number) => `${value}`,
      },
    },
    series: [
      {
        name: '营业收入',
        type: 'bar',
        barMaxWidth: 18,
        barGap: '24%',
        data: revenueData,
      },
      {
        name: '归母净利润',
        type: 'bar',
        barMaxWidth: 18,
        data: netProfitData,
      },
    ],
  };
}
