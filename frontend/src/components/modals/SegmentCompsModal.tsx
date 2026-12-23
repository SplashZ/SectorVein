import { useEffect, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  AlertTriangle,
  ArrowUpDown,
  BarChart3,
  Copy,
  Download,
  FileText,
  Info,
  Loader2,
  X,
} from 'lucide-react';
import { fetchThemeComps } from '../../api/client';
import type { CompsPeerRow } from '../../types/graph';
import { formatMultiple, formatPercent, getAshareDeltaClass } from '../../utils/financialFormat';
import { buildCompsCsv, buildCompsMarkdownTable, downloadTextFile } from '../../utils/reportExport';

interface SegmentCompsModalProps {
  themeSlug: string;
  themeName: string;
  initialSubSegment?: string | null;
  onClose: () => void;
  onSelectEntity: (entityId: number) => void;
  onNotify?: (tone: 'success' | 'warning' | 'error', text: string) => void;
}

type SortField =
  | 'total_mv'
  | 'pct_chg'
  | 'pe_ttm'
  | 'pb'
  | 'turnover_rate'
  | 'revenue_yoy'
  | 'net_profit_yoy'
  | 'gross_margin'
  | 'roe'
  | 'rd_ratio'
  | 'purity_score';

const SORT_COLUMNS: Array<{ key: SortField; label: string; unit?: string }> = [
  { key: 'total_mv', label: '总市值', unit: '亿' },
  { key: 'pct_chg', label: '涨跌幅' },
  { key: 'pe_ttm', label: 'PE (TTM)' },
  { key: 'pb', label: 'PB' },
  { key: 'revenue_yoy', label: '营收同比' },
  { key: 'net_profit_yoy', label: '净利同比' },
  { key: 'gross_margin', label: '毛利率' },
  { key: 'roe', label: 'ROE' },
  { key: 'rd_ratio', label: '研发率' },
  { key: 'purity_score', label: '纯度' },
];

export function SegmentCompsModal({
  themeSlug,
  themeName,
  initialSubSegment = null,
  onClose,
  onSelectEntity,
  onNotify,
}: SegmentCompsModalProps) {
  const [selectedSegment, setSelectedSegment] = useState<string>(initialSubSegment ?? '');
  const [selectedLayer, setSelectedLayer] = useState<string>('');
  const [sortField, setSortField] = useState<SortField>('total_mv');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc');

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  const { data, isLoading, error } = useQuery({
    queryKey: ['theme-comps', themeSlug, selectedSegment, selectedLayer],
    queryFn: () =>
      fetchThemeComps(themeSlug, {
        sub_segment: selectedSegment || undefined,
        layer_code: selectedLayer || undefined,
      }),
  });

  const summaryMap = useMemo(() => {
    const m = new Map<string, (typeof data extends undefined ? never : NonNullable<typeof data>['metrics_summary'][number])>();
    for (const item of data?.metrics_summary ?? []) {
      m.set(item.metric, item);
    }
    return m;
  }, [data]);

  const sortedPeers = useMemo(() => {
    const peers = [...(data?.peers ?? [])];
    peers.sort((a, b) => {
      const va = a[sortField];
      const vb = b[sortField];
      if (va === null || va === undefined) return 1;
      if (vb === null || vb === undefined) return -1;
      return sortDir === 'asc' ? va - vb : vb - va;
    });
    return peers;
  }, [data, sortField, sortDir]);

  const handleSort = (field: SortField) => {
    if (sortField === field) {
      setSortDir((d) => (d === 'desc' ? 'asc' : 'desc'));
    } else {
      setSortField(field);
      setSortDir(field === 'pe_ttm' || field === 'pb' ? 'asc' : 'desc');
    }
  };

  const handleExportCsv = () => {
    if (!data) return;
    const csv = buildCompsCsv(data);
    downloadTextFile(`${data.slice_label.replace(/[\\/:*?"<>|]/g, '_')}_Comps.csv`, csv, 'text/csv;charset=utf-8');
    onNotify?.('success', '已导出同环节横向对比 CSV');
  };

  const handleExportMd = () => {
    if (!data) return;
    const md = buildCompsMarkdownTable(data);
    downloadTextFile(`${data.slice_label.replace(/[\\/:*?"<>|]/g, '_')}_Comps.md`, md, 'text/markdown;charset=utf-8');
    onNotify?.('success', '已导出同环节横向对比 Markdown');
  };

  const handleCopyMd = async () => {
    if (!data) return;
    const md = buildCompsMarkdownTable(data);
    try {
      await navigator.clipboard.writeText(md);
      onNotify?.('success', '已复制横向对比 Markdown 表格至剪贴板');
    } catch {
      handleExportMd();
    }
  };

  const renderStatCell = (metric: SortField, statField: 'median' | 'p25' | 'p75') => {
    if (metric === 'purity_score') return '—';
    const val = summaryMap.get(metric)?.[statField];
    if (val === null || val === undefined) return '—';
    if (metric === 'total_mv') return `${val.toFixed(1)}亿`;
    if (metric === 'pe_ttm' || metric === 'pb') return `${val.toFixed(1)}x`;
    return `${val > 0 && (metric === 'pct_chg' || metric.endsWith('_yoy')) ? '+' : ''}${val.toFixed(1)}%`;
  };

  const renderPeerCell = (peer: CompsPeerRow, col: SortField) => {
    const val = peer[col];
    if (col === 'purity_score') {
      return (
        <span className="tabular-nums rounded-full bg-blue-50 px-2 py-0.5 text-[11px] font-semibold text-blue-700">
          {peer.purity_score}
        </span>
      );
    }
    if (val === null || val === undefined) {
      return <span className="text-slate-300">—</span>;
    }
    if (col === 'total_mv') {
      return <span className="tabular-nums font-medium text-ink-primary">{val.toFixed(1)}</span>;
    }
    if (col === 'pct_chg' || col === 'revenue_yoy' || col === 'net_profit_yoy') {
      return (
        <span className={`tabular-nums font-medium ${getAshareDeltaClass(val)}`}>
          {formatPercent(val, true, col === 'pct_chg' ? 2 : 1)}
        </span>
      );
    }
    if (col === 'pe_ttm') {
      const prem = peer.pe_vs_median_pct;
      return (
        <div className="flex flex-col items-end leading-tight">
          <span className="tabular-nums font-semibold text-ink-primary">{formatMultiple(val)}</span>
          {prem !== null && (
            <span
              className={`tabular-nums text-[10px] ${
                prem > 15 ? 'text-amber-700' : prem < -15 ? 'text-emerald-700' : 'text-slate-400'
              }`}
            >
              {prem > 0 ? '+' : ''}
              {prem.toFixed(0)}%
            </span>
          )}
        </div>
      );
    }
    if (col === 'pb') {
      return <span className="tabular-nums text-ink-primary">{formatMultiple(val)}</span>;
    }
    return <span className="tabular-nums text-ink-secondary">{formatPercent(val, false, 1)}</span>;
  };

  return (
    <div
      data-testid="comps-modal"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 p-4 backdrop-blur-[2px]"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="flex max-h-[88vh] w-full max-w-6xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
        {/* Header */}
        <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-3.5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-50 text-blue-700">
              <BarChart3 className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-[15px] font-semibold text-ink-primary">
                同环节横向对比（Comps）· {themeName}
              </h2>
              <p className="text-[11.5px] text-ink-secondary">
                28 位高精度统计基准（中位数 / P25 / P75），自动剔除负分母并显式披露缺项与低样本警示
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              data-testid="comps-segment-select"
              value={selectedSegment}
              onChange={(e) => {
                setSelectedSegment(e.target.value);
                if (e.target.value) setSelectedLayer('');
              }}
              className="h-8 rounded-lg border border-slate-200 bg-slate-50 px-2.5 text-[12px] font-medium text-ink-primary focus:border-blue-500 focus:bg-white focus:outline-none"
            >
              <option value="">全板块 A 股</option>
              {(data?.available_segments ?? []).map((seg) => (
                <option key={seg} value={seg}>
                  细分赛道：{seg}
                </option>
              ))}
            </select>

            <select
              value={selectedLayer}
              onChange={(e) => {
                setSelectedLayer(e.target.value);
                if (e.target.value) setSelectedSegment('');
              }}
              className="h-8 rounded-lg border border-slate-200 bg-slate-50 px-2.5 text-[12px] font-medium text-ink-secondary focus:border-blue-500 focus:bg-white focus:outline-none"
            >
              <option value="">全部层级</option>
              <option value="upstream">仅上游</option>
              <option value="midstream">仅中游</option>
              <option value="downstream">仅下游</option>
            </select>

            <button
              type="button"
              data-testid="comps-export-csv-btn"
              disabled={!data || data.peer_count === 0}
              onClick={handleExportCsv}
              className="inline-flex h-8 items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 text-[11.5px] font-medium text-ink-secondary transition hover:border-blue-300 hover:text-blue-700 disabled:opacity-40"
            >
              <Download className="h-3.5 w-3.5" />
              CSV
            </button>
            <button
              type="button"
              data-testid="comps-export-md-btn"
              disabled={!data || data.peer_count === 0}
              onClick={handleExportMd}
              className="inline-flex h-8 items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 text-[11.5px] font-medium text-ink-secondary transition hover:border-blue-300 hover:text-blue-700 disabled:opacity-40"
            >
              <FileText className="h-3.5 w-3.5" />
              Markdown
            </button>
            <button
              type="button"
              disabled={!data || data.peer_count === 0}
              onClick={() => void handleCopyMd()}
              title="复制 Markdown 对比表"
              className="inline-flex h-8 items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 text-[11.5px] font-medium text-ink-secondary transition hover:border-blue-300 hover:text-blue-700 disabled:opacity-40"
            >
              <Copy className="h-3.5 w-3.5" />
              复制
            </button>

            <button
              type="button"
              data-testid="comps-close-btn"
              onClick={onClose}
              aria-label="关闭横向对比"
              className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Body */}
        <div className="editorial-scroll flex-1 space-y-3.5 overflow-y-auto px-5 py-4">
          {isLoading && (
            <div className="flex items-center justify-center gap-2 py-12 text-[13px] text-slate-400">
              <Loader2 className="h-4 w-4 animate-spin text-blue-600" />
              正在汇总同环节可比数据...
            </div>
          )}

          {error && (
            <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-[12px] text-red-700">
              加载失败：{error instanceof Error ? error.message : '未知错误'}
            </div>
          )}

          {data && (
            <>
              {/* Low-sample warnings */}
              {data.low_sample_warnings.length > 0 && (
                <div
                  data-testid="comps-low-sample-warnings"
                  className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50/85 px-3.5 py-2.5 text-[11.5px] text-amber-900"
                >
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
                  <div className="space-y-0.5">
                    <div className="font-semibold">低样本统计提示（有效样本 &lt; 3 家）</div>
                    <div>{data.low_sample_warnings.join('；')}</div>
                  </div>
                </div>
              )}

              {/* Comps Table */}
              <div className="overflow-x-auto rounded-xl border border-slate-200">
                <table data-testid="comps-table" className="w-full border-collapse text-left text-[12px]">
                  <thead>
                    <tr className="border-b border-slate-200 bg-slate-50/95 text-[11px] font-semibold text-ink-secondary">
                      <th className="sticky left-0 z-10 bg-slate-50/95 px-3 py-2.5">标的 / 代码</th>
                      <th className="px-2.5 py-2.5">细分赛道</th>
                      {SORT_COLUMNS.map((col) => (
                        <th key={col.key} className="px-2.5 py-2.5 text-right">
                          <button
                            type="button"
                            onClick={() => handleSort(col.key)}
                            className={`inline-flex items-center justify-end gap-0.5 whitespace-nowrap transition hover:text-blue-700 ${
                              sortField === col.key ? 'text-blue-700' : ''
                            }`}
                          >
                            {col.label}
                            {col.unit ? `(${col.unit})` : ''}
                            <ArrowUpDown className="h-3 w-3 opacity-60" />
                          </button>
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 bg-white">
                    {/* Institutional Benchmark Rows pinned at top */}
                    {data.peer_count > 0 && (
                      <>
                        <tr
                          data-testid="comps-median-row"
                          className="bg-blue-50/55 font-semibold text-blue-900"
                        >
                          <td className="sticky left-0 bg-blue-50/90 px-3 py-2">中位数 (Median)</td>
                          <td className="px-2.5 py-2 text-[11px] text-blue-700">
                            {data.peer_count} 家基准
                          </td>
                          {SORT_COLUMNS.map((col) => (
                            <td key={col.key} className="tabular-nums px-2.5 py-2 text-right">
                              {renderStatCell(col.key, 'median')}
                            </td>
                          ))}
                        </tr>
                        <tr className="bg-slate-50/70 text-[11px] text-ink-secondary">
                          <td className="sticky left-0 bg-slate-50/95 px-3 py-1.5 font-medium">
                            P25 / P75 分位区间
                          </td>
                          <td className="px-2.5 py-1.5 text-slate-400">四分位带</td>
                          {SORT_COLUMNS.map((col) => (
                            <td key={col.key} className="tabular-nums px-2.5 py-1.5 text-right text-[10.5px]">
                              {col.key === 'purity_score'
                                ? '—'
                                : `${renderStatCell(col.key, 'p25')} ~ ${renderStatCell(col.key, 'p75')}`}
                            </td>
                          ))}
                        </tr>
                      </>
                    )}

                    {/* Peer Rows */}
                    {sortedPeers.length === 0 ? (
                      <tr>
                        <td
                          colSpan={SORT_COLUMNS.length + 2}
                          className="px-4 py-10 text-center text-[12px] text-slate-400"
                        >
                          当前切片暂无可比 A 股标的
                        </td>
                      </tr>
                    ) : (
                      sortedPeers.map((peer) => (
                        <tr
                          key={peer.entity_id}
                          className="transition hover:bg-slate-50/80"
                        >
                          <td className="sticky left-0 bg-white px-3 py-2">
                            <button
                              type="button"
                              onClick={() => {
                                onClose();
                                onSelectEntity(peer.entity_id);
                              }}
                              className="group flex flex-col text-left"
                            >
                              <span className="font-semibold text-ink-primary group-hover:text-blue-700 group-hover:underline">
                                {peer.name}
                              </span>
                              <span className="tabular-nums text-[10.5px] text-ink-muted">
                                {peer.stock_code ?? '—'}
                              </span>
                            </button>
                          </td>
                          <td className="max-w-[130px] truncate px-2.5 py-2 text-[11px] text-ink-secondary">
                            {peer.sub_segment}
                          </td>
                          {SORT_COLUMNS.map((col) => (
                            <td key={col.key} className="px-2.5 py-2 text-right">
                              {renderPeerCell(peer, col.key)}
                            </td>
                          ))}
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>

              {/* Explicit Disclosures: Excluded Peers & Omitted Metrics */}
              {(data.excluded_peers.length > 0 || data.omitted_metrics.length > 0) && (
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  {data.excluded_peers.length > 0 && (
                    <div
                      data-testid="comps-excluded-peers"
                      className="rounded-xl border border-slate-200/85 bg-slate-50/75 p-3 text-[11px]"
                    >
                      <div className="mb-1.5 flex items-center gap-1.5 font-semibold text-ink-primary">
                        <Info className="h-3.5 w-3.5 text-slate-500" />
                        负分母 / 缺失剔除披露（{data.excluded_peers.length} 项）
                      </div>
                      <div className="max-h-28 space-y-1 overflow-y-auto text-ink-secondary">
                        {data.excluded_peers.map((ex, idx) => (
                          <div key={`${ex.entity_id}-${ex.metric}-${idx}`}>
                            <span className="font-medium text-ink-primary">{ex.name}</span>
                            <span className="tabular-nums text-slate-400"> ({ex.stock_code ?? '—'})</span>
                            <span> · {ex.metric_label}：</span>
                            <span>{ex.reason}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {data.omitted_metrics.length > 0 && (
                    <div
                      data-testid="comps-omitted-metrics"
                      className="rounded-xl border border-slate-200/85 bg-slate-50/75 p-3 text-[11px]"
                    >
                      <div className="mb-1.5 flex items-center gap-1.5 font-semibold text-ink-primary">
                        <Info className="h-3.5 w-3.5 text-slate-500" />
                        缺项指标披露（{data.omitted_metrics.length} 项）
                      </div>
                      <div className="space-y-1 text-ink-secondary">
                        {data.omitted_metrics.map((om, idx) => (
                          <div key={idx}>• {om}</div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
