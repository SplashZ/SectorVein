import { useEffect, useMemo, useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import {
  AlertTriangle,
  ArrowDownToLine,
  CheckCircle2,
  GitBranch,
  Loader2,
  Lock,
  PlusCircle,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import { commitTopologyRefresh } from '../../api/client';
import type {
  StaleResolutionAction,
  StatusTier,
  ThemeLayer,
  TopologyRefreshCommitResponse,
  TopologyRefreshPreviewResponse,
} from '../../types/graph';
import { formatPercent, formatSyncTimestamp, formatYuanYi, getAsharePillClass } from '../../utils/financialFormat';
import {
  buildTopologyCommitPayload,
  getOriginSourceLabel,
  initTopologyReviewDraft,
  selectInitialReviewTab,
  summarizeTopologyCommitDraft,
} from '../../utils/topologyRefreshHelper';

interface TopologyRefreshModalProps {
  themeSlug: string;
  themeName: string;
  layers: ThemeLayer[];
  preview: TopologyRefreshPreviewResponse;
  followUpSyncSummary?: string | null;
  onSkipTopologyAndSync?: (() => void) | null;
  onClose: () => void;
  onCommitted: (res: TopologyRefreshCommitResponse) => void;
  onNotify: (tone: 'success' | 'warning' | 'error', text: string) => void;
}

type ReviewTab = 'added' | 'updated' | 'stale';

const LAYER_LABEL: Record<string, string> = {
  upstream: '上游',
  midstream: '中游',
  downstream: '下游',
};

const STATUS_OPTIONS: Array<{ value: StatusTier; label: string }> = [
  { value: 'CORE_LEADER', label: '核心龙头' },
  { value: 'KEY_PLAYER', label: '骨干主力' },
  { value: 'ELASTIC', label: '弹性关联' },
];

export function TopologyRefreshModal({
  themeSlug,
  themeName,
  layers,
  preview,
  followUpSyncSummary = null,
  onSkipTopologyAndSync = null,
  onClose,
  onCommitted,
  onNotify,
}: TopologyRefreshModalProps) {
  const [activeTab, setActiveTab] = useState<ReviewTab>(() =>
    selectInitialReviewTab(
      preview.added_candidates,
      preview.updated_items.length,
      preview.stale_items.length,
    ),
  );
  const [draft, setDraft] = useState(() => initTopologyReviewDraft(preview));

  useEffect(() => {
    setDraft(initTopologyReviewDraft(preview));
    setActiveTab(
      selectInitialReviewTab(
        preview.added_candidates,
        preview.updated_items.length,
        preview.stale_items.length,
      ),
    );
  }, [preview]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  const summary = useMemo(() => summarizeTopologyCommitDraft(preview, draft), [preview, draft]);

  const commitMutation = useMutation({
    mutationFn: () => commitTopologyRefresh(themeSlug, buildTopologyCommitPayload(preview, draft)),
    onSuccess: (res) => {
      onCommitted(res);
    },
    onError: (err) => {
      onNotify('error', err instanceof Error ? err.message : '提交拓扑增量变更失败');
    },
  });

  const toggleAllAdded = (checked: boolean) => {
    setDraft((prev) => {
      const nextMap = { ...prev.addedMap };
      for (const item of preview.added_candidates) {
        if (nextMap[item.stock_code]) {
          nextMap[item.stock_code] = { ...nextMap[item.stock_code], checked };
        }
      }
      return { ...prev, addedMap: nextMap };
    });
  };

  const setStaleAction = (entityId: number, action: StaleResolutionAction) => {
    setDraft((prev) => ({
      ...prev,
      staleActionMap: {
        ...prev.staleActionMap,
        [entityId]: action,
      },
    }));
  };

  const layerOptions = useMemo(() => {
    if (layers.length > 0) {
      return layers.map((l) => ({
        code: l.code as 'upstream' | 'midstream' | 'downstream',
        label: LAYER_LABEL[l.code] ?? l.name.split('：')[0],
      }));
    }
    return [
      { code: 'upstream' as const, label: '上游' },
      { code: 'midstream' as const, label: '中游' },
      { code: 'downstream' as const, label: '下游' },
    ];
  }, [layers]);

  return (
    <div
      data-testid="topology-refresh-modal"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-xs"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget && !commitMutation.isPending) onClose();
      }}
    >
      <div className="flex max-h-[88vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
        {/* Header */}
        <div className="flex shrink-0 items-center justify-between border-b border-slate-200/90 px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#0F172A] text-white shadow-xs">
              <GitBranch className="h-4 w-4" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-[16px] font-bold tracking-tight text-ink-primary">
                  「{themeName}」拓扑增量刷新审阅台
                </h2>
                <span className="tabular-nums rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-ink-muted">
                  核验于 {formatSyncTimestamp(preview.checked_at)}
                </span>
              </div>
              <p className="mt-0.5 text-[12px] text-ink-secondary">{preview.message}</p>
            </div>
          </div>

          <button
            type="button"
            data-testid="close-topology-modal-btn"
            disabled={commitMutation.isPending}
            onClick={onClose}
            aria-label="关闭弹窗"
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700 disabled:opacity-50"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        {preview.decision === 'UP_TO_DATE' ? (
          <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-emerald-200 bg-emerald-50 text-emerald-600">
              <CheckCircle2 className="h-6 w-6" />
            </div>
            <h3 className="mt-3.5 text-[15px] font-bold text-ink-primary">
              当前产业链拓扑已是最新状态
            </h3>
            <p className="mt-1.5 max-w-lg text-[12.5px] leading-relaxed text-ink-secondary">
              上游有效成分（<span className="tabular-nums font-semibold">{preview.upstream_count}</span> 家）与当前图谱（
              <span className="tabular-nums font-semibold">{preview.existing_a_share_count}</span> 家 A 股）指纹一致，且存量节点均无新增失活或退市风险信号。
            </p>
            <button
              type="button"
              onClick={onClose}
              className="mt-6 rounded-xl bg-[#0F172A] px-5 py-2 text-[12.5px] font-semibold text-white transition hover:bg-slate-800"
            >
              完成并返回图谱
            </button>
          </div>
        ) : preview.decision === 'SANITY_GUARD_ABORTED' ? (
          <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-amber-200 bg-amber-50 text-amber-600">
              <ShieldAlert className="h-6 w-6" />
            </div>
            <h3 className="mt-3.5 text-[15px] font-bold text-ink-primary">
              已触发数据完整性防断崖保护
            </h3>
            <p className="mt-1.5 max-w-lg text-[12.5px] leading-relaxed text-ink-secondary">
              {preview.sanity_warning ?? preview.message}
            </p>
            <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
              <button
                type="button"
                onClick={onClose}
                className="rounded-xl border border-slate-200 bg-white px-5 py-2 text-[12.5px] font-semibold text-ink-primary transition hover:bg-slate-50"
              >
                仅关闭（现有图谱未变更）
              </button>
              {onSkipTopologyAndSync && (
                <button
                  type="button"
                  data-testid="skip-topo-continue-sync-btn"
                  onClick={onSkipTopologyAndSync}
                  className="rounded-xl bg-[#0F172A] px-5 py-2 text-[12.5px] font-semibold text-white transition hover:bg-slate-800"
                >
                  跳过拓扑，仅同步行情与财报
                </button>
              )}
            </div>
          </div>
        ) : (
          <>
            {/* Summary Metrics Strip & Tabs */}
            <div className="shrink-0 border-b border-slate-200/85 bg-slate-50/70 px-6 py-3">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-1.5 rounded-xl border border-slate-200/90 bg-white p-1">
                  <button
                    type="button"
                    data-testid="topo-tab-added"
                    onClick={() => setActiveTab('added')}
                    className={[
                      'inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px] font-semibold transition',
                      activeTab === 'added'
                        ? 'bg-[#0F172A] text-white shadow-xs'
                        : 'text-ink-secondary hover:bg-slate-100',
                    ].join(' ')}
                  >
                    <PlusCircle className="h-3.5 w-3.5" />
                    新增入图候选
                    <span className="tabular-nums rounded-full bg-blue-500/20 px-1.5 py-[1px] text-[11px]">
                      {summary.addedCount}/{preview.added_candidates.length}
                    </span>
                  </button>

                  <button
                    type="button"
                    data-testid="topo-tab-updated"
                    onClick={() => setActiveTab('updated')}
                    className={[
                      'inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px] font-semibold transition',
                      activeTab === 'updated'
                        ? 'bg-[#0F172A] text-white shadow-xs'
                        : 'text-ink-secondary hover:bg-slate-100',
                    ].join(' ')}
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    存量增量合并
                    <span className="tabular-nums rounded-full bg-emerald-500/20 px-1.5 py-[1px] text-[11px]">
                      {summary.updatedCount}/{preview.updated_items.length}
                    </span>
                  </button>

                  <button
                    type="button"
                    data-testid="topo-tab-stale"
                    onClick={() => setActiveTab('stale')}
                    className={[
                      'inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px] font-semibold transition',
                      activeTab === 'stale'
                        ? 'bg-[#0F172A] text-white shadow-xs'
                        : 'text-ink-secondary hover:bg-slate-100',
                    ].join(' ')}
                  >
                    <AlertTriangle className="h-3.5 w-3.5" />
                    疑似失活复核
                    <span className="tabular-nums rounded-full bg-amber-500/25 px-1.5 py-[1px] text-[11px]">
                      {preview.stale_items.length}
                    </span>
                  </button>
                </div>

                <div className="tabular-nums text-[11.5px] text-ink-muted">
                  上游有效 <span className="font-semibold text-ink-secondary">{preview.upstream_count}</span> 家 ·
                  存量健康无变化 <span className="font-semibold text-ink-secondary">{preview.unchanged_count}</span> 家
                </div>
              </div>
            </div>

            {/* Scrollable Tab Content */}
            <div className="editorial-scroll flex-1 overflow-y-auto px-6 py-4">
              {activeTab === 'added' && (
                <div>
                  {preview.added_candidates.length === 0 ? (
                    <div className="rounded-xl border border-dashed border-slate-200 py-10 text-center text-[12.5px] text-ink-muted">
                      本次未发现尚未入图的新增候选标的
                    </div>
                  ) : (
                    <>
                      <div className="mb-3 flex items-center justify-between text-[12px]">
                        <span className="text-ink-secondary">
                          已智能推断所属泳道、细分赛道与地位分级，入图时将直接复用预取实时行情并自动连线锚点。
                        </span>
                        <div className="flex shrink-0 items-center gap-2">
                          <button
                            type="button"
                            onClick={() => toggleAllAdded(true)}
                            className="font-medium text-blue-600 hover:text-blue-800"
                          >
                            全选
                          </button>
                          <span className="text-slate-300">|</span>
                          <button
                            type="button"
                            onClick={() => toggleAllAdded(false)}
                            className="font-medium text-slate-500 hover:text-slate-700"
                          >
                            全不选
                          </button>
                        </div>
                      </div>

                      <div className="space-y-2.5">
                        {preview.added_candidates.map((item) => {
                          const sel = draft.addedMap[item.stock_code] ?? {
                            checked: item.default_checked,
                            layer_code: item.layer_code,
                            sub_segment: item.sub_segment,
                            status_tier: item.status_tier,
                          };
                          return (
                            <div
                              key={item.stock_code}
                              data-testid={`topo-added-row-${item.stock_code}`}
                              className={[
                                'rounded-xl border p-3.5 transition',
                                sel.checked
                                  ? 'border-blue-200/90 bg-blue-50/25'
                                  : 'border-slate-200/80 bg-slate-50/40 opacity-75',
                              ].join(' ')}
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <label className="flex cursor-pointer items-center gap-2.5">
                                  <input
                                    type="checkbox"
                                    checked={sel.checked}
                                    onChange={(e) =>
                                      setDraft((prev) => ({
                                        ...prev,
                                        addedMap: {
                                          ...prev.addedMap,
                                          [item.stock_code]: { ...sel, checked: e.target.checked },
                                        },
                                      }))
                                    }
                                    className="h-4 w-4 rounded border-slate-300 text-blue-600"
                                  />
                                  <span className="text-[13.5px] font-bold text-ink-primary">
                                    {item.name}
                                  </span>
                                  <span className="tabular-nums text-[12px] font-medium text-ink-muted">
                                    {item.stock_code}
                                  </span>
                                  {item.total_mv !== null && (
                                    <span className="tabular-nums rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-ink-secondary">
                                      市值 {formatYuanYi(item.total_mv)}
                                    </span>
                                  )}
                                  {item.pct_chg !== null && (
                                    <span
                                      className={`tabular-nums rounded px-1.5 py-0.5 text-[11px] font-semibold ${getAsharePillClass(
                                        item.pct_chg,
                                      )}`}
                                    >
                                      {formatPercent(item.pct_chg, true)}
                                    </span>
                                  )}
                                </label>

                                <div className="flex flex-wrap items-center gap-1.5">
                                  <select
                                    aria-label={`${item.name}所属泳道`}
                                    value={sel.layer_code}
                                    onChange={(e) =>
                                      setDraft((prev) => ({
                                        ...prev,
                                        addedMap: {
                                          ...prev.addedMap,
                                          [item.stock_code]: {
                                            ...sel,
                                            layer_code: e.target.value as 'upstream' | 'midstream' | 'downstream',
                                          },
                                        },
                                      }))
                                    }
                                    className="h-7 rounded-lg border border-slate-200 bg-white px-2 text-[11.5px] font-medium text-ink-primary"
                                  >
                                    {layerOptions.map((opt) => (
                                      <option key={opt.code} value={opt.code}>
                                        {opt.label}
                                      </option>
                                    ))}
                                  </select>

                                  <input
                                    type="text"
                                    aria-label={`${item.name}细分赛道`}
                                    value={sel.sub_segment}
                                    onChange={(e) =>
                                      setDraft((prev) => ({
                                        ...prev,
                                        addedMap: {
                                          ...prev.addedMap,
                                          [item.stock_code]: { ...sel, sub_segment: e.target.value },
                                        },
                                      }))
                                    }
                                    className="h-7 w-32 rounded-lg border border-slate-200 bg-white px-2 text-[11.5px] font-medium text-ink-primary"
                                  />

                                  <select
                                    aria-label={`${item.name}地位分级`}
                                    value={sel.status_tier}
                                    onChange={(e) =>
                                      setDraft((prev) => ({
                                        ...prev,
                                        addedMap: {
                                          ...prev.addedMap,
                                          [item.stock_code]: {
                                            ...sel,
                                            status_tier: e.target.value as StatusTier,
                                          },
                                        },
                                      }))
                                    }
                                    className="h-7 rounded-lg border border-slate-200 bg-white px-2 text-[11.5px] font-medium text-ink-primary"
                                  >
                                    {STATUS_OPTIONS.map((opt) => (
                                      <option key={opt.value} value={opt.value}>
                                        {opt.label}
                                      </option>
                                    ))}
                                  </select>
                                </div>
                              </div>

                              <p className="mt-2 line-clamp-2 pl-6 text-[12px] leading-relaxed text-ink-secondary">
                                {item.logic_summary}
                              </p>
                            </div>
                          );
                        })}
                      </div>
                    </>
                  )}
                </div>
              )}

              {activeTab === 'updated' && (
                <div>
                  {preview.updated_items.length === 0 ? (
                    <div className="rounded-xl border border-dashed border-slate-200 py-10 text-center text-[12.5px] text-ink-muted">
                      存量节点无需要追加的新披露线索（人工锁定字段已全程受保护）
                    </div>
                  ) : (
                    <div className="space-y-2.5">
                      {preview.updated_items.map((item) => {
                        const checked = draft.updatedCheckedIds.has(item.entity_id);
                        return (
                          <div
                            key={item.entity_id}
                            data-testid={`topo-updated-row-${item.entity_id}`}
                            className={[
                              'rounded-xl border p-3.5 transition',
                              checked
                                ? 'border-emerald-200/90 bg-emerald-50/20'
                                : 'border-slate-200/80 bg-slate-50/40 opacity-75',
                            ].join(' ')}
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <label className="flex cursor-pointer items-center gap-2.5">
                                <input
                                  type="checkbox"
                                  checked={checked}
                                  onChange={(e) =>
                                    setDraft((prev) => {
                                      const next = new Set(prev.updatedCheckedIds);
                                      if (e.target.checked) next.add(item.entity_id);
                                      else next.delete(item.entity_id);
                                      return { ...prev, updatedCheckedIds: next };
                                    })
                                  }
                                  className="h-4 w-4 rounded border-slate-300 text-emerald-600"
                                />
                                <span className="text-[13.5px] font-bold text-ink-primary">
                                  {item.name}
                                </span>
                                {item.stock_code && (
                                  <span className="tabular-nums text-[12px] text-ink-muted">
                                    {item.stock_code}
                                  </span>
                                )}
                                <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-ink-secondary">
                                  {item.sub_segment}
                                </span>
                              </label>

                              <div className="flex flex-wrap items-center gap-1.5">
                                <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-800">
                                  {item.change_summary}
                                </span>
                                {item.skipped_locked_fields.length > 0 && (
                                  <span className="inline-flex items-center gap-1 rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-800">
                                    <Lock className="h-3 w-3" />
                                    已保护锁定字段 ({item.skipped_locked_fields.length})
                                  </span>
                                )}
                              </div>
                            </div>

                            {item.new_evidence_excerpt && (
                              <div className="mt-2 rounded-lg border border-slate-200/70 bg-white px-3 py-2 text-[12px] leading-relaxed text-ink-secondary">
                                <div className="text-[11px] font-semibold text-ink-primary">
                                  {item.new_evidence_title}
                                </div>
                                <p className="mt-0.5 line-clamp-2">{item.new_evidence_excerpt}</p>
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}

              {activeTab === 'stale' && (
                <div>
                  {preview.stale_items.length === 0 ? (
                    <div className="rounded-xl border border-dashed border-slate-200 py-10 text-center text-[12.5px] text-ink-muted">
                      存量节点健康度良好，未检测到源端移出、证伪、证据超180天老化或退市风险信号
                    </div>
                  ) : (
                    <>
                      <div className="mb-3 rounded-xl border border-amber-200/80 bg-amber-50/70 px-3.5 py-2.5 text-[12px] text-amber-900">
                        <strong>保守防误删策略已生效：</strong>
                        人工锁定、活跃投资论点及近期实锤节点已自动锁定为「保留」；其余疑似失活节点默认选中「降级沉底」（收折进赛道底部并标待复核，不丢失历史档案），如需彻底清理可手动切为「移出主题」。
                      </div>

                      <div className="space-y-2.5">
                        {preview.stale_items.map((item) => {
                          const action = draft.staleActionMap[item.entity_id] ?? 'DEMOTE';
                          return (
                            <div
                              key={item.entity_id}
                              data-testid={`topo-stale-row-${item.entity_id}`}
                              className={[
                                'rounded-xl border p-3.5 transition',
                                action === 'REMOVE'
                                  ? 'border-red-200 bg-red-50/35'
                                  : action === 'DEMOTE'
                                    ? 'border-amber-200/90 bg-amber-50/25'
                                    : 'border-slate-200 bg-white',
                              ].join(' ')}
                            >
                              <div className="flex flex-wrap items-center justify-between gap-3">
                                <div className="flex flex-wrap items-center gap-2">
                                  <span className="text-[13.5px] font-bold text-ink-primary">
                                    {item.name}
                                  </span>
                                  {item.stock_code && (
                                    <span className="tabular-nums text-[12px] text-ink-muted">
                                      {item.stock_code}
                                    </span>
                                  )}
                                  <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-ink-secondary">
                                    {LAYER_LABEL[item.layer_code] ?? item.layer_code} · {item.sub_segment}
                                  </span>
                                  <span className="rounded border border-slate-200 bg-white px-1.5 py-0.5 text-[10.5px] text-ink-muted">
                                    来源：{getOriginSourceLabel(item.origin_source)}
                                  </span>
                                  {item.is_protected && (
                                    <span
                                      title={item.protection_reasons.join(' · ')}
                                      className="inline-flex items-center gap-1 rounded-full border border-blue-200 bg-blue-50 px-2 py-0.5 text-[11px] font-semibold text-blue-800"
                                    >
                                      <ShieldCheck className="h-3 w-3" />
                                      保护中：{item.protection_reasons[0]}
                                    </span>
                                  )}
                                </div>

                                {/* 3-way resolution segmented buttons */}
                                <div className="flex shrink-0 items-center rounded-lg border border-slate-200 bg-slate-100/80 p-0.5 text-[11.5px]">
                                  <button
                                    type="button"
                                    data-testid={`stale-action-keep-${item.entity_id}`}
                                    onClick={() =>
                                      setStaleAction(
                                        item.entity_id,
                                        item.is_protected ? 'KEEP' : 'VERIFY_KEEP',
                                      )
                                    }
                                    className={[
                                      'inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-medium transition',
                                      action === 'KEEP' || action === 'VERIFY_KEEP'
                                        ? 'bg-white font-semibold text-emerald-700 shadow-xs'
                                        : 'text-ink-secondary hover:text-ink-primary',
                                    ].join(' ')}
                                  >
                                    <ShieldCheck className="h-3 w-3" />
                                    {item.is_protected ? '保护保留' : '确认常驻'}
                                  </button>

                                  <button
                                    type="button"
                                    data-testid={`stale-action-demote-${item.entity_id}`}
                                    onClick={() => setStaleAction(item.entity_id, 'DEMOTE')}
                                    className={[
                                      'inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-medium transition',
                                      action === 'DEMOTE'
                                        ? 'bg-white font-semibold text-amber-800 shadow-xs'
                                        : 'text-ink-secondary hover:text-ink-primary',
                                    ].join(' ')}
                                  >
                                    <ArrowDownToLine className="h-3 w-3" />
                                    降级沉底
                                  </button>

                                  <button
                                    type="button"
                                    data-testid={`stale-action-remove-${item.entity_id}`}
                                    onClick={() => setStaleAction(item.entity_id, 'REMOVE')}
                                    className={[
                                      'inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-medium transition',
                                      action === 'REMOVE'
                                        ? 'bg-red-600 font-semibold text-white shadow-xs'
                                        : 'text-ink-secondary hover:text-red-600',
                                    ].join(' ')}
                                  >
                                    <Trash2 className="h-3 w-3" />
                                    移出主题
                                  </button>
                                </div>
                              </div>

                              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                                <span className="tabular-nums text-[11px] font-medium text-ink-muted">
                                  失活信号（评分 {item.staleness_score}）：
                                </span>
                                {item.signals.map((sig) => (
                                  <span
                                    key={sig.code}
                                    className={[
                                      'rounded-full border px-2 py-0.5 text-[11px] font-semibold',
                                      sig.severity === 'HIGH'
                                        ? 'border-red-200 bg-red-50 text-red-700'
                                        : sig.severity === 'MEDIUM'
                                          ? 'border-amber-200 bg-amber-50 text-amber-800'
                                          : 'border-slate-200 bg-slate-100 text-slate-600',
                                    ].join(' ')}
                                  >
                                    {sig.label}
                                  </span>
                                ))}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </>
                  )}
                </div>
              )}
            </div>

            {/* Footer */}
            <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-t border-slate-200/90 bg-slate-50/80 px-6 py-3.5">
              <div className="space-y-0.5 text-[12px]">
                <div className="tabular-nums text-ink-secondary">
                  待应用变更：新增 <strong className="text-blue-700">{summary.addedCount}</strong> 家 ·
                  更新线索 <strong className="text-emerald-700">{summary.updatedCount}</strong> 家 ·
                  降级沉底 <strong className="text-amber-700">{summary.demoteCount}</strong> 家 ·
                  移出 <strong className="text-red-600">{summary.removeCount}</strong> 家
                  {summary.verifyKeepCount > 0 && (
                    <>
                      {' '}· 确认常驻 <strong className="text-ink-primary">{summary.verifyKeepCount}</strong> 家
                    </>
                  )}
                </div>
                {followUpSyncSummary && (
                  <div className="text-[11px] font-medium text-indigo-700">
                    落库后自动接力：{followUpSyncSummary}
                  </div>
                )}
              </div>

              <div className="flex items-center gap-2.5">
                <button
                  type="button"
                  disabled={commitMutation.isPending}
                  onClick={onClose}
                  className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-[12.5px] font-medium text-ink-secondary transition hover:bg-slate-50 disabled:opacity-50"
                >
                  取消
                </button>
                <button
                  type="button"
                  data-testid="commit-topology-refresh-btn"
                  disabled={commitMutation.isPending}
                  onClick={() => commitMutation.mutate()}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-[#0F172A] px-4 py-2 text-[12.5px] font-semibold text-white shadow-xs transition hover:bg-slate-800 disabled:opacity-60"
                >
                  {commitMutation.isPending ? (
                    <>
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      正在原子写入图谱...
                    </>
                  ) : (
                    <>
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      {followUpSyncSummary ? '确认应用并继续同步' : '确认应用拓扑变更'}
                    </>
                  )}
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
