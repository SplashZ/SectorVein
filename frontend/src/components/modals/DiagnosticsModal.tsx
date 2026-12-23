import { useEffect } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Activity,
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  RefreshCw,
  ShieldCheck,
  X,
} from 'lucide-react';
import { fetchSystemDiagnostics } from '../../api/client';

interface DiagnosticsModalProps {
  onClose: () => void;
}

const STATUS_STYLE = {
  OK: {
    pill: 'border-emerald-200 bg-emerald-50 text-emerald-700',
    icon: CheckCircle2,
    iconColor: 'text-emerald-600',
    label: '正常',
  },
  WARN: {
    pill: 'border-amber-200 bg-amber-50 text-amber-800',
    icon: AlertTriangle,
    iconColor: 'text-amber-600',
    label: '提示',
  },
  ERROR: {
    pill: 'border-red-200 bg-red-50 text-red-700',
    icon: AlertCircle,
    iconColor: 'text-red-600',
    label: '异常',
  },
} as const;

export function DiagnosticsModal({ onClose }: DiagnosticsModalProps) {
  const { data, isLoading, isFetching, error, refetch } = useQuery({
    queryKey: ['system-diagnostics'],
    queryFn: fetchSystemDiagnostics,
    staleTime: 5_000,
  });

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  const overallMeta = data ? STATUS_STYLE[data.overall_status] ?? STATUS_STYLE.OK : null;

  return (
    <div
      data-testid="diagnostics-modal"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 p-4 backdrop-blur-[2px]"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="flex max-h-[85vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
        {/* Header */}
        <div className="flex shrink-0 items-center justify-between border-b border-slate-100 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-white">
              <ShieldCheck className="h-4 w-4" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-[15px] font-semibold text-ink-primary">系统健康与数据源诊断</h2>
                {data && overallMeta && (
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold ${overallMeta.pill}`}
                  >
                    {overallMeta.label} · v{data.version}
                  </span>
                )}
              </div>
              <p className="text-[11px] text-ink-muted">
                离线环境自检、数据源三态熔断器状态与近期请求追踪（敏感路径与凭据已自动脱敏）
              </p>
            </div>
          </div>

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => void refetch()}
              disabled={isFetching}
              className="inline-flex h-8 items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 text-[12px] font-medium text-ink-secondary transition hover:border-blue-300 hover:text-blue-700 disabled:opacity-60"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${isFetching ? 'animate-spin' : ''}`} />
              刷新
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="关闭诊断窗口"
              className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Body */}
        <div className="editorial-scroll flex-1 space-y-5 overflow-y-auto px-5 py-4">
          {isLoading && (
            <div className="py-10 text-center text-[13px] text-slate-400">正在收集系统诊断信息...</div>
          )}

          {error && (
            <div className="rounded-xl border border-red-200 bg-red-50/80 p-4 text-[12px] text-red-700">
              获取诊断信息失败：{error instanceof Error ? error.message : '未知错误'}
            </div>
          )}

          {data && (
            <>
              {/* 1. Core checks */}
              <section>
                <h3 className="mb-2 text-[12px] font-semibold text-ink-primary">基础环境与存储自检</h3>
                <div className="divide-y divide-slate-100 rounded-xl border border-slate-200/80 bg-slate-50/40">
                  {data.checks.map((chk) => {
                    const meta = STATUS_STYLE[chk.status] ?? STATUS_STYLE.OK;
                    const Icon = meta.icon;
                    return (
                      <div key={chk.name} className="flex items-start justify-between gap-3 px-3.5 py-2.5">
                        <div className="flex items-start gap-2">
                          <Icon className={`mt-0.5 h-3.5 w-3.5 shrink-0 ${meta.iconColor}`} />
                          <div>
                            <div className="text-[12px] font-medium text-ink-primary">{chk.detail}</div>
                            <div className="text-[10.5px] text-ink-muted">{chk.name}</div>
                          </div>
                        </div>
                        <span
                          className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${meta.pill}`}
                        >
                          {meta.label}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </section>

              {/* 2. Circuit Breakers */}
              <section>
                <div className="mb-2 flex items-center justify-between">
                  <h3 className="text-[12px] font-semibold text-ink-primary">数据源三态熔断器</h3>
                  <span className="text-[11px] text-ink-muted">按上游子域独立限流与冷却</span>
                </div>
                {data.circuit_breakers.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-slate-200 px-4 py-4 text-center text-[12px] text-ink-muted">
                    本次运行尚未触发上游网络调用，所有熔断器均处于空闲就绪态。
                  </div>
                ) : (
                  <div className="overflow-hidden rounded-xl border border-slate-200/80">
                    <table className="w-full text-left text-[11.5px]">
                      <thead className="bg-slate-50 text-[11px] text-ink-muted">
                        <tr>
                          <th className="px-3 py-2 font-medium">上游域桶</th>
                          <th className="px-3 py-2 font-medium">状态</th>
                          <th className="px-3 py-2 text-right font-medium">成功 / 失败</th>
                          <th className="px-3 py-2 text-right font-medium">冷却剩余</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {data.circuit_breakers.map((cb) => (
                          <tr key={cb.host_key} className="bg-white">
                            <td className="px-3 py-2 font-medium text-ink-primary">{cb.host_key}</td>
                            <td className="px-3 py-2">
                              <span
                                className={[
                                  'rounded-full px-2 py-0.5 text-[10px] font-semibold',
                                  cb.state === 'CLOSED'
                                    ? 'bg-emerald-50 text-emerald-700'
                                    : cb.state === 'HALF_OPEN'
                                      ? 'bg-amber-50 text-amber-800'
                                      : 'bg-red-50 text-red-700',
                                ].join(' ')}
                              >
                                {cb.state}
                              </span>
                            </td>
                            <td className="tabular-nums px-3 py-2 text-right text-ink-secondary">
                              {cb.total_success} / {cb.total_failure}
                            </td>
                            <td className="tabular-nums px-3 py-2 text-right text-ink-muted">
                              {cb.retry_after_seconds > 0 ? `${cb.retry_after_seconds}s` : '—'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>

              {/* 3. Recent Provider Runs */}
              <section>
                <div className="mb-2 flex items-center gap-1.5">
                  <Activity className="h-3.5 w-3.5 text-blue-600" />
                  <h3 className="text-[12px] font-semibold text-ink-primary">
                    近期上游调用追踪（最近 {data.recent_provider_runs.length} 条）
                  </h3>
                </div>
                {data.recent_provider_runs.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-slate-200 px-4 py-4 text-center text-[12px] text-ink-muted">
                    暂无近期上游调用记录。
                  </div>
                ) : (
                  <div className="max-h-48 overflow-y-auto rounded-xl border border-slate-200/80">
                    <table className="w-full text-left text-[11px]">
                      <thead className="sticky top-0 bg-slate-50 text-ink-muted">
                        <tr>
                          <th className="px-3 py-1.5 font-medium">域桶 / 操作</th>
                          <th className="px-3 py-1.5 font-medium">结果</th>
                          <th className="px-3 py-1.5 text-right font-medium">耗时</th>
                          <th className="px-3 py-1.5 font-medium">摘要</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {data.recent_provider_runs.map((run, idx) => (
                          <tr key={`${run.timestamp}-${idx}`} className="bg-white">
                            <td className="px-3 py-1.5 text-ink-primary">
                              <span className="font-medium">{run.host_key}</span>
                              <span className="ml-1 text-ink-muted">· {run.operation}</span>
                            </td>
                            <td className="px-3 py-1.5">
                              <span
                                className={`font-semibold ${run.success ? 'text-emerald-600' : 'text-red-600'}`}
                              >
                                {run.success ? '成功' : run.error_type || '失败'}
                              </span>
                            </td>
                            <td className="tabular-nums px-3 py-1.5 text-right text-ink-secondary">
                              {run.latency_ms}ms
                            </td>
                            <td className="max-w-[200px] truncate px-3 py-1.5 text-ink-muted" title={run.error_message ?? ''}>
                              {run.error_message || '—'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
