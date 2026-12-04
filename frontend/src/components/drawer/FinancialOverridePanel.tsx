import { useEffect, useState } from 'react';
import { Loader2, Lock, Unlock, X } from 'lucide-react';
import type { FinancialOverridePayload, FinancialReport } from '../../types/graph';

interface FinancialOverridePanelProps {
  reports: FinancialReport[];
  periodType: 'QUARTER' | 'ANNUAL';
  isSaving: boolean;
  errorMessage?: string | null;
  onSave: (payload: FinancialOverridePayload) => void;
  onClose: () => void;
}

const INPUT_CLASS =
  'h-8 w-full rounded-lg border border-slate-200 bg-white px-2 text-[12px] tabular-nums text-ink-primary focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15';

function toInputStr(val: number | null | undefined): string {
  return val === null || val === undefined ? '' : String(val);
}

function parseOptionalNumber(raw: string): number | null {
  const s = raw.trim();
  if (!s) return null;
  const n = Number(s);
  return Number.isFinite(n) ? n : null;
}

export function FinancialOverridePanel({
  reports,
  periodType,
  isSaving,
  errorMessage,
  onSave,
  onClose,
}: FinancialOverridePanelProps) {
  const latest = reports.length > 0 ? reports[reports.length - 1] : null;
  const [selectedPeriod, setSelectedPeriod] = useState<string>(
    latest?.report_period ?? (periodType === 'QUARTER' ? '2026Q3' : '2025FY'),
  );
  const [revenue, setRevenue] = useState(toInputStr(latest?.revenue));
  const [revenueYoy, setRevenueYoy] = useState(toInputStr(latest?.revenue_yoy));
  const [netProfit, setNetProfit] = useState(toInputStr(latest?.net_profit));
  const [netProfitYoy, setNetProfitYoy] = useState(toInputStr(latest?.net_profit_yoy));
  const [grossMargin, setGrossMargin] = useState(toInputStr(latest?.gross_margin));
  const [netMargin, setNetMargin] = useState(toInputStr(latest?.net_margin));
  const [rdRatio, setRdRatio] = useState(toInputStr(latest?.rd_ratio));
  const [roe, setRoe] = useState(toInputStr(latest?.roe));
  const [locked, setLocked] = useState<boolean>(true);

  const matchedReport = reports.find((r) => r.report_period === selectedPeriod) ?? null;

  useEffect(() => {
    const target = reports.find((r) => r.report_period === selectedPeriod);
    if (target) {
      setRevenue(toInputStr(target.revenue));
      setRevenueYoy(toInputStr(target.revenue_yoy));
      setNetProfit(toInputStr(target.net_profit));
      setNetProfitYoy(toInputStr(target.net_profit_yoy));
      setGrossMargin(toInputStr(target.gross_margin));
      setNetMargin(toInputStr(target.net_margin));
      setRdRatio(toInputStr(target.rd_ratio));
      setRoe(toInputStr(target.roe));
      setLocked(true);
    }
  }, [selectedPeriod, reports]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedPeriod.trim()) return;
    onSave({
      report_period: selectedPeriod.trim().toUpperCase(),
      period_type: periodType,
      revenue: parseOptionalNumber(revenue),
      revenue_yoy: parseOptionalNumber(revenueYoy),
      net_profit: parseOptionalNumber(netProfit),
      net_profit_yoy: parseOptionalNumber(netProfitYoy),
      gross_margin: parseOptionalNumber(grossMargin),
      net_margin: parseOptionalNumber(netMargin),
      rd_ratio: parseOptionalNumber(rdRatio),
      roe: parseOptionalNumber(roe),
      manual_override: locked,
    });
  };

  return (
    <form
      data-testid="financial-override-panel"
      onSubmit={handleSubmit}
      className="space-y-2.5 rounded-xl border border-amber-200/90 bg-amber-50/40 p-3.5"
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-[12px] font-semibold text-amber-900">
          <Lock className="h-3.5 w-3.5 text-amber-600" />
          手动补录与防覆盖锁定（{periodType === 'QUARTER' ? '单季度' : '年度'}）
        </div>
        <button
          type="button"
          onClick={onClose}
          className="rounded p-1 text-slate-400 hover:bg-white hover:text-slate-700"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>

      {/* Period Picker or Custom Input */}
      <div className="flex items-center gap-2">
        <input
          data-testid="fin-override-period-input"
          type="text"
          list="fin-periods-datalist"
          value={selectedPeriod}
          onChange={(e) => setSelectedPeriod(e.target.value)}
          placeholder={periodType === 'QUARTER' ? '如 2026Q3' : '如 2025FY'}
          className={`${INPUT_CLASS} max-w-[130px] font-semibold`}
        />
        <datalist id="fin-periods-datalist">
          {reports.map((r) => (
            <option key={r.report_period} value={r.report_period} />
          ))}
        </datalist>

        {matchedReport?.manual_override && (
          <button
            type="button"
            data-testid="fin-unlock-btn"
            disabled={isSaving}
            onClick={() =>
              onSave({
                report_period: matchedReport.report_period,
                period_type: periodType,
                manual_override: false,
              })
            }
            className="inline-flex h-8 items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 text-[11px] font-medium text-ink-secondary hover:border-blue-300 hover:text-blue-700"
          >
            <Unlock className="h-3 w-3" />
            解锁此期
          </button>
        )}
      </div>

      {/* Numeric Fields */}
      <div className="grid grid-cols-2 gap-2">
        <div>
          <label className="mb-0.5 block text-[11px] text-slate-500">营业收入（亿元）</label>
          <input
            data-testid="fin-override-revenue-input"
            type="number"
            step="0.01"
            value={revenue}
            onChange={(e) => setRevenue(e.target.value)}
            className={INPUT_CLASS}
          />
        </div>
        <div>
          <label className="mb-0.5 block text-[11px] text-slate-500">营收同比（%）</label>
          <input
            type="number"
            step="0.01"
            value={revenueYoy}
            onChange={(e) => setRevenueYoy(e.target.value)}
            className={INPUT_CLASS}
          />
        </div>
        <div>
          <label className="mb-0.5 block text-[11px] text-slate-500">归母净利润（亿元）</label>
          <input
            data-testid="fin-override-netprofit-input"
            type="number"
            step="0.01"
            value={netProfit}
            onChange={(e) => setNetProfit(e.target.value)}
            className={INPUT_CLASS}
          />
        </div>
        <div>
          <label className="mb-0.5 block text-[11px] text-slate-500">净利同比（%）</label>
          <input
            type="number"
            step="0.01"
            value={netProfitYoy}
            onChange={(e) => setNetProfitYoy(e.target.value)}
            className={INPUT_CLASS}
          />
        </div>
        <div>
          <label className="mb-0.5 block text-[11px] text-slate-500">销售毛利率（%）</label>
          <input
            type="number"
            step="0.01"
            value={grossMargin}
            onChange={(e) => setGrossMargin(e.target.value)}
            className={INPUT_CLASS}
          />
        </div>
        <div>
          <label className="mb-0.5 block text-[11px] text-slate-500">销售净利率（%）</label>
          <input
            type="number"
            step="0.01"
            value={netMargin}
            onChange={(e) => setNetMargin(e.target.value)}
            className={INPUT_CLASS}
          />
        </div>
        <div>
          <label className="mb-0.5 block text-[11px] text-slate-500">研发费用率（%）</label>
          <input
            type="number"
            step="0.01"
            value={rdRatio}
            onChange={(e) => setRdRatio(e.target.value)}
            className={INPUT_CLASS}
          />
        </div>
        <div>
          <label className="mb-0.5 block text-[11px] text-slate-500">ROE（%）</label>
          <input
            type="number"
            step="0.01"
            value={roe}
            onChange={(e) => setRoe(e.target.value)}
            className={INPUT_CLASS}
          />
        </div>
      </div>

      <label className="flex items-center gap-2 text-[11px] text-amber-900">
        <input
          type="checkbox"
          checked={locked}
          onChange={(e) => setLocked(e.target.checked)}
          className="h-3.5 w-3.5 rounded border-amber-300 accent-amber-600"
        />
        开启防覆盖锁定（开启后自动同步将永久跳过此报告期，直到手动解锁）
      </label>

      {errorMessage && (
        <div className="rounded-md border border-red-200 bg-red-50 px-2.5 py-1.5 text-[11px] text-red-700">
          {errorMessage}
        </div>
      )}

      <div className="flex justify-end gap-2 pt-1">
        <button
          type="button"
          onClick={onClose}
          className="rounded-lg border border-slate-200 bg-white px-3 py-1 text-[11px] font-medium text-ink-secondary hover:bg-slate-50"
        >
          取消
        </button>
        <button
          type="submit"
          data-testid="fin-override-save-btn"
          disabled={isSaving}
          className="inline-flex items-center gap-1 rounded-lg bg-amber-600 px-3 py-1 text-[11px] font-semibold text-white hover:bg-amber-700 disabled:opacity-60"
        >
          {isSaving ? <Loader2 className="h-3 w-3 animate-spin" /> : <Lock className="h-3 w-3" />}
          {isSaving ? '保存中...' : locked ? '保存并锁定' : '保存（不锁定）'}
        </button>
      </div>
    </form>
  );
}
