import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ChevronDown,
  ChevronUp,
  Clock,
  Loader2,
  Plus,
  RefreshCw,
  Target,
  Trash2,
} from 'lucide-react';
import {
  createEntityThesis,
  deleteThesis,
  fetchEntityTheses,
  triggerThesisReview,
  updateThesis,
} from '../../api/client';
import type { ThesisHorizonReview, ThesisItem } from '../../types/graph';
import { formatPercent, getAshareDeltaClass } from '../../utils/financialFormat';

interface ThesisReviewSectionProps {
  themeSlug: string;
  entityId: number;
  entityName: string;
  latestClose?: number | null;
  onNotify?: (tone: 'success' | 'warning' | 'error', text: string) => void;
}

const STATUS_BADGE: Record<ThesisItem['status'], { label: string; className: string }> = {
  ACTIVE: { label: '跟踪中', className: 'border-blue-200 bg-blue-50 text-blue-700' },
  CLOSED: { label: '已闭环', className: 'border-emerald-200 bg-emerald-50 text-emerald-700' },
  INVALIDATED: { label: '已证伪', className: 'border-red-200 bg-red-50 text-red-700' },
};

function todayIsoLocal(): string {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function ReviewPill({ rev }: { rev: ThesisHorizonReview }) {
  if (rev.status === 'PENDING') {
    return (
      <div
        title={rev.note}
        className="rounded-lg border border-slate-200/80 bg-slate-50 px-2 py-1.5 text-[10.5px]"
      >
        <div className="flex items-center justify-between text-slate-400">
          <span className="font-semibold text-ink-secondary">{rev.horizon}</span>
          <span>未到期</span>
        </div>
        <div className="tabular-nums mt-0.5 text-[10px] text-slate-400">{rev.target_date}</div>
      </div>
    );
  }
  if (rev.status === 'UNAVAILABLE') {
    return (
      <div
        title={rev.note}
        className="rounded-lg border border-amber-200/80 bg-amber-50/70 px-2 py-1.5 text-[10.5px]"
      >
        <div className="flex items-center justify-between text-amber-800">
          <span className="font-semibold">{rev.horizon}</span>
          <span>待复盘</span>
        </div>
        <div className="mt-0.5 truncate text-[10px] text-amber-700">无历史收盘</div>
      </div>
    );
  }
  return (
    <div
      title={rev.note}
      className="rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-[10.5px]"
    >
      <div className="flex items-center justify-between">
        <span className="font-semibold text-ink-primary">{rev.horizon}</span>
        <span className={`tabular-nums font-bold ${getAshareDeltaClass(rev.stock_return_pct)}`}>
          {formatPercent(rev.stock_return_pct, true, 1)}
        </span>
      </div>
      <div className="tabular-nums mt-0.5 flex items-center justify-between text-[10px] text-slate-400">
        <span>超额</span>
        <span className={getAshareDeltaClass(rev.excess_return_pct)}>
          {rev.excess_return_pct !== null ? formatPercent(rev.excess_return_pct, true, 1) : '—'}
        </span>
      </div>
    </div>
  );
}

export function ThesisReviewSection({
  themeSlug,
  entityId,
  entityName,
  latestClose,
  onNotify,
}: ThesisReviewSectionProps) {
  const queryClient = useQueryClient();
  const [expanded, setExpanded] = useState(false);
  const [showCreate, setShowCreate] = useState(false);

  const [title, setTitle] = useState('');
  const [coreThesis, setCoreThesis] = useState('');
  const [invalidation, setInvalidation] = useState('');
  const [openedDate, setOpenedDate] = useState(() => todayIsoLocal());

  const { data: theses = [], isLoading } = useQuery({
    queryKey: ['entity-theses', themeSlug, entityId],
    queryFn: () => fetchEntityTheses(themeSlug, entityId),
  });

  const invalidate = () =>
    queryClient.invalidateQueries({ queryKey: ['entity-theses', themeSlug, entityId] });

  const createMutation = useMutation({
    mutationFn: () =>
      createEntityThesis(themeSlug, entityId, {
        title: title.trim(),
        core_thesis: coreThesis.trim(),
        invalidation_criteria: invalidation.trim(),
        opened_date: openedDate,
        entry_price: openedDate === todayIsoLocal() && latestClose ? latestClose : undefined,
      }),
    onSuccess: async () => {
      await invalidate();
      setTitle('');
      setCoreThesis('');
      setInvalidation('');
      setShowCreate(false);
      setExpanded(true);
      onNotify?.('success', `已为「${entityName}」建立投资论点并锁定基准`);
    },
    onError: (err) => {
      onNotify?.('error', `创建论点失败：${err instanceof Error ? err.message : '未知错误'}`);
    },
  });

  const reviewMutation = useMutation({
    mutationFn: (thesisId: number) => triggerThesisReview(thesisId),
    onSuccess: async () => {
      await invalidate();
      onNotify?.('success', '已完成到期周期（1M/3M/6M）严格无前瞻复盘');
    },
    onError: (err) => {
      onNotify?.('error', `复盘失败：${err instanceof Error ? err.message : '未知错误'}`);
    },
  });

  const statusMutation = useMutation({
    mutationFn: ({ id, status }: { id: number; status: ThesisItem['status'] }) =>
      updateThesis(id, { status }),
    onSuccess: async () => {
      await invalidate();
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (thesisId: number) => deleteThesis(thesisId),
    onSuccess: async () => {
      await invalidate();
      onNotify?.('success', '已删除该投资论点');
    },
  });

  return (
    <section
      data-testid="thesis-review-section"
      className="rounded-xl border border-slate-200/80 bg-white p-3.5 shadow-xs"
    >
      <div className="flex items-center justify-between gap-2">
        <button
          type="button"
          data-testid="thesis-toggle-btn"
          onClick={() => setExpanded((v) => !v)}
          className="flex items-center gap-1.5 text-[12px] font-semibold text-ink-primary hover:text-blue-700"
        >
          <Target className="h-3.5 w-3.5 text-blue-600" />
          <span>投资论点与 1M/3M/6M 复盘</span>
          <span className="tabular-nums rounded-full bg-slate-100 px-1.5 py-[1px] text-[10px] font-medium text-slate-600">
            {theses.length}
          </span>
          {expanded ? (
            <ChevronUp className="h-3.5 w-3.5 text-slate-400" />
          ) : (
            <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
          )}
        </button>

        <button
          type="button"
          data-testid="thesis-open-create-btn"
          onClick={() => {
            setExpanded(true);
            setShowCreate((v) => !v);
          }}
          className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10.5px] font-medium text-ink-secondary transition hover:border-blue-300 hover:bg-blue-50/50 hover:text-blue-700"
        >
          <Plus className="h-3 w-3" />
          {showCreate ? '收起' : '记录论点'}
        </button>
      </div>

      {expanded && (
        <div className="mt-3 space-y-2.5">
          {showCreate && (
            <form
              data-testid="thesis-create-form"
              onSubmit={(e) => {
                e.preventDefault();
                if (!title.trim() || !coreThesis.trim()) return;
                createMutation.mutate();
              }}
              className="space-y-2 rounded-lg border border-blue-200/80 bg-blue-50/25 p-2.5 text-[11.5px]"
            >
              <div className="grid grid-cols-3 gap-2">
                <input
                  data-testid="thesis-title-input"
                  type="text"
                  required
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="论点标题（如：液冷份额放量）"
                  className="col-span-2 h-8 rounded-md border border-slate-200 bg-white px-2 text-[11.5px]"
                />
                <input
                  data-testid="thesis-date-input"
                  type="date"
                  value={openedDate}
                  onChange={(e) => setOpenedDate(e.target.value)}
                  className="tabular-nums h-8 rounded-md border border-slate-200 bg-white px-2 text-[11px]"
                />
              </div>
              <textarea
                data-testid="thesis-core-input"
                required
                rows={2}
                value={coreThesis}
                onChange={(e) => setCoreThesis(e.target.value)}
                placeholder="核心看多逻辑与催化节点..."
                className="w-full rounded-md border border-slate-200 bg-white p-2 text-[11.5px]"
              />
              <input
                data-testid="thesis-invalidation-input"
                type="text"
                value={invalidation}
                onChange={(e) => setInvalidation(e.target.value)}
                placeholder="证伪条件（可选，如：毛利率连续下滑 / 份额丢失）"
                className="h-8 w-full rounded-md border border-slate-200 bg-white px-2 text-[11.5px]"
              />
              <div className="flex items-center justify-between pt-0.5 text-[10.5px] text-slate-400">
                <span>基准默认对比沪深300（000300），严格按 ≤ 到期日收盘复盘</span>
                <button
                  type="submit"
                  data-testid="thesis-submit-btn"
                  disabled={createMutation.isPending}
                  className="inline-flex h-7 items-center gap-1 rounded-md bg-blue-600 px-3 text-[11px] font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
                >
                  {createMutation.isPending && <Loader2 className="h-3 w-3 animate-spin" />}
                  锁定建档
                </button>
              </div>
            </form>
          )}

          {isLoading ? (
            <div className="text-[11px] text-slate-400">加载论点中...</div>
          ) : theses.length === 0 ? (
            <div className="rounded-lg border border-dashed border-slate-200 bg-slate-50/50 px-3 py-2.5 text-[11px] text-slate-400">
              暂未记录投资论点。点击右上角「记录论点」锁定开仓日与基准，系统将按 1M/3M/6M 严控无未来函数复盘超额收益。
            </div>
          ) : (
            <div className="space-y-2.5">
              {theses.map((item) => {
                const badge = STATUS_BADGE[item.status] ?? STATUS_BADGE.ACTIVE;
                return (
                  <div
                    key={item.id}
                    data-testid={`thesis-card-${item.id}`}
                    className="rounded-lg border border-slate-200/85 bg-slate-50/45 p-2.5 text-[11.5px]"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-semibold text-ink-primary">{item.title}</span>
                          <span
                            className={`rounded-full border px-1.5 py-[0.5px] text-[10px] font-semibold ${badge.className}`}
                          >
                            {badge.label}
                          </span>
                        </div>
                        <div className="tabular-nums mt-0.5 flex flex-wrap items-center gap-2 text-[10.5px] text-slate-400">
                          <span className="inline-flex items-center gap-0.5">
                            <Clock className="h-2.5 w-2.5" />
                            {item.opened_date}
                          </span>
                          <span>
                            入场价 {item.entry_price !== null ? `¥${item.entry_price.toFixed(2)}` : '待补'}
                          </span>
                          <span>基准 {item.benchmark_code}</span>
                        </div>
                      </div>

                      <div className="flex shrink-0 items-center gap-1">
                        <button
                          type="button"
                          data-testid={`thesis-review-btn-${item.id}`}
                          disabled={reviewMutation.isPending}
                          onClick={() => reviewMutation.mutate(item.id)}
                          title="触发到期 1M/3M/6M 历史收盘价复盘"
                          className="inline-flex items-center gap-0.5 rounded border border-slate-200 bg-white px-1.5 py-0.5 text-[10px] font-medium text-ink-secondary hover:border-blue-300 hover:text-blue-700 disabled:opacity-50"
                        >
                          <RefreshCw className={`h-2.5 w-2.5 ${reviewMutation.isPending ? 'animate-spin' : ''}`} />
                          复盘
                        </button>
                        <select
                          value={item.status}
                          onChange={(e) =>
                            statusMutation.mutate({
                              id: item.id,
                              status: e.target.value as ThesisItem['status'],
                            })
                          }
                          className="h-5 rounded border border-slate-200 bg-white px-1 text-[10px] text-ink-secondary"
                        >
                          <option value="ACTIVE">跟踪中</option>
                          <option value="CLOSED">已闭环</option>
                          <option value="INVALIDATED">已证伪</option>
                        </select>
                        <button
                          type="button"
                          data-testid={`thesis-delete-btn-${item.id}`}
                          onClick={() => deleteMutation.mutate(item.id)}
                          title="删除该论点"
                          className="rounded p-0.5 text-slate-300 hover:bg-red-50 hover:text-red-600"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      </div>
                    </div>

                    <p className="mt-1.5 leading-relaxed text-ink-secondary">{item.core_thesis}</p>
                    {item.invalidation_criteria && (
                      <div className="mt-1 rounded bg-amber-50/70 px-2 py-1 text-[10.5px] text-amber-900">
                        <span className="font-semibold">证伪条件：</span>
                        {item.invalidation_criteria}
                      </div>
                    )}

                    <div className="mt-2 grid grid-cols-3 gap-1.5">
                      {item.reviews.map((rev) => (
                        <ReviewPill key={rev.horizon} rev={rev} />
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
