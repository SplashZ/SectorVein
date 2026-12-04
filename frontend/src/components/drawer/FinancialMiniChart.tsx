import { useEffect, useRef } from 'react';
import { BarChart } from 'echarts/charts';
import { GridComponent, TooltipComponent } from 'echarts/components';
import * as echarts from 'echarts/core';
import { CanvasRenderer } from 'echarts/renderers';
import { BarChart3, Lock, RefreshCw } from 'lucide-react';
import type { FinancialReport } from '../../types/graph';
import { buildFinancialChartOption } from '../../utils/financialFormat';

echarts.use([BarChart, GridComponent, TooltipComponent, CanvasRenderer]);

export type FinancialPeriodTab = 'QUARTER' | 'ANNUAL';

interface FinancialMiniChartProps {
  reports: FinancialReport[];
  periodTab: FinancialPeriodTab;
  onPeriodTabChange: (tab: FinancialPeriodTab) => void;
  stockCode: string | null;
  isSyncing?: boolean;
  onSyncStockFinancials?: (stockCode: string) => void;
}

export function FinancialMiniChart({
  reports,
  periodTab,
  onPeriodTabChange,
  stockCode,
  isSyncing = false,
  onSyncStockFinancials,
}: FinancialMiniChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);

  const hasLocked = reports.some((r) => r.manual_override);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || reports.length === 0) {
      if (chartRef.current) {
        chartRef.current.dispose();
        chartRef.current = null;
      }
      return;
    }

    if (!chartRef.current) {
      chartRef.current = echarts.init(el, undefined, { renderer: 'canvas' });
    }
    chartRef.current.setOption(buildFinancialChartOption(reports), true);

    const observer = new ResizeObserver(() => {
      chartRef.current?.resize();
    });
    observer.observe(el);

    return () => {
      observer.disconnect();
    };
  }, [reports]);

  useEffect(() => {
    return () => {
      chartRef.current?.dispose();
      chartRef.current = null;
    };
  }, []);

  return (
    <div
      data-testid="financial-mini-chart"
      className="rounded-xl border border-slate-200/80 bg-white p-3.5 shadow-card"
    >
      {/* Header: Title + Segmented Tab Toggle */}
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-[11px] text-ink-secondary">
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-[2px] bg-[#3B82F6]" />
            营收
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-[2px] bg-[#0EA5E9]" />
            归母净利
          </span>
          <span className="text-[10px] text-slate-400">单位：亿元</span>
          {hasLocked && (
            <span
              title="包含人工修正并锁定的财报数据，自动同步不会覆盖"
              className="inline-flex items-center gap-0.5 rounded bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-700"
            >
              <Lock className="h-2.5 w-2.5" />
              含锁定
            </span>
          )}
        </div>

        <div className="inline-flex items-center rounded-lg border border-slate-200/80 bg-slate-100/80 p-0.5">
          <button
            type="button"
            data-testid="fin-tab-quarter"
            onClick={() => onPeriodTabChange('QUARTER')}
            className={[
              'rounded-md px-2 py-0.5 text-[11px] font-medium transition',
              periodTab === 'QUARTER'
                ? 'bg-white text-ink-primary shadow-xs'
                : 'text-ink-secondary hover:text-ink-primary',
            ].join(' ')}
          >
            近 4 季度
          </button>
          <button
            type="button"
            data-testid="fin-tab-annual"
            onClick={() => onPeriodTabChange('ANNUAL')}
            className={[
              'rounded-md px-2 py-0.5 text-[11px] font-medium transition',
              periodTab === 'ANNUAL'
                ? 'bg-white text-ink-primary shadow-xs'
                : 'text-ink-secondary hover:text-ink-primary',
            ].join(' ')}
          >
            近 3 年度
          </button>
        </div>
      </div>

      {/* Chart Area or Graceful Empty State */}
      {reports.length > 0 ? (
        <div ref={containerRef} className="mt-2 h-[210px] w-full" />
      ) : (
        <div
          data-testid="financial-empty-state"
          className="mt-3 flex h-[176px] flex-col items-center justify-center rounded-lg border border-dashed border-slate-200 bg-slate-50/70 px-4 text-center"
        >
          <BarChart3 className="h-6 w-6 text-slate-300" />
          <div className="mt-2 text-[12px] font-medium text-ink-secondary">
            暂无{periodTab === 'QUARTER' ? '近 4 季度' : '近 3 年度'}财报数据
          </div>
          <p className="mt-1 text-[11px] text-slate-400">
            可点击下方按钮立即拉取该标的实盘财报（支持多源自动降级）
          </p>
          {stockCode && onSyncStockFinancials && (
            <button
              type="button"
              disabled={isSyncing}
              onClick={() => onSyncStockFinancials(stockCode)}
              className="mt-3 inline-flex items-center gap-1.5 rounded-lg border border-blue-200 bg-blue-50 px-3 py-1.5 text-[11px] font-semibold text-blue-700 transition hover:bg-blue-100 disabled:cursor-not-allowed disabled:opacity-60"
            >
              <RefreshCw className={`h-3 w-3 ${isSyncing ? 'animate-spin' : ''}`} />
              {isSyncing ? '正在同步财报...' : '立即同步该股财报'}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
