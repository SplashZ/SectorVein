import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  ArrowRight,
  Award,
  BarChart3,
  BookOpen,
  Building2,
  Compass,
  Crown,
  Download,
  ExternalLink,
  FileText,
  GitBranch,
  Image as ImageIcon,
  Layers,
  Link2,
  Loader2,
  Lock,
  Unlock,
  Package,
  Pencil,
  Plus,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import {
  createThemeRelation,
  deleteThemeEntity,
  deleteThemeRelation,
  fetchEntityCrossThemes,
  fetchEntityDetail,
  patchEntityHealthStatus,
  updateThemeEntity,
  upsertManualFinancial,
} from '../../api/client';
import type {
  Credibility,
  EntityUpdatePayload,
  FinancialOverridePayload,
  GraphNodeData,
  RelationTier,
  RelationType,
  StatusTier,
} from '../../types/graph';
import {
  formatMultiple,
  formatPercent,
  formatPrice,
  formatYuanYi,
  getAshareDeltaClass,
  getAsharePillClass,
} from '../../utils/financialFormat';
import { getFreshnessMeta } from '../../utils/evidenceFreshness';
import {
  buildEntityMarkdownReport,
  downloadTextFile,
  exportEntityCardPng,
} from '../../utils/reportExport';
import { EntityEditForm } from './EntityEditForm';
import { FinancialMiniChart, type FinancialPeriodTab } from './FinancialMiniChart';
import { FinancialOverridePanel } from './FinancialOverridePanel';
import { ConsensusAndPreviewSection, IntelResearchTab } from './IntelResearchTab';
import { ThesisReviewSection } from './ThesisReviewSection';

type DrawerTab = 'profile' | 'financials' | 'intel';

interface StockDetailDrawerProps {
  themeSlug: string;
  themeName: string;
  layers: Array<{ code: string; name: string }>;
  entityId: number;
  corePaths: number[][];
  nodeMap: Map<number, GraphNodeData>;
  isSyncingMarket?: boolean;
  isSyncingFinancials?: boolean;
  onSyncStockMarket?: (stockCode: string) => void;
  onSyncStockFinancials?: (stockCode: string) => void;
  onNotify?: (tone: 'success' | 'warning' | 'error', text: string) => void;
  onEntityDeleted?: () => void;
  onSwitchTheme?: (slug: string) => void;
  onClose: () => void;
  onSelectEntity: (entityId: number) => void;
}

const TIER_LABEL: Record<RelationTier, { text: string; className: string }> = {
  CORE: { text: '核心锚点', className: 'bg-slate-900 text-white' },
  DIRECT: { text: '直接供应/伙伴', className: 'bg-blue-50 text-blue-700 border border-blue-200' },
  INDIRECT: { text: '二级间接供应', className: 'bg-sky-50 text-sky-700 border border-sky-200' },
  EQUITY: { text: '股权参股/关联', className: 'bg-amber-50 text-amber-700 border border-amber-200' },
};

const STATUS_LABEL: Record<StatusTier, { text: string; dots: string; desc: string; badgeClass: string }> = {
  CORE_LEADER: {
    text: '核心龙头',
    dots: '●●●',
    desc: '产业链主干高绑定代表标的',
    badgeClass: 'border-amber-200/90 bg-amber-50/90 text-amber-800',
  },
  KEY_PLAYER: {
    text: '骨干主力',
    dots: '●●○',
    desc: '关键环节核心参与者',
    badgeClass: 'border-blue-200/90 bg-blue-50/80 text-blue-800',
  },
  ELASTIC: {
    text: '弹性关联',
    dots: '●○○',
    desc: '间接传导 / 参股弹性标的',
    badgeClass: 'border-slate-200 bg-slate-100/90 text-slate-700',
  },
};

const CRED_LABEL: Record<Credibility, { text: string; className: string }> = {
  CONFIRMED: { text: '实锤', className: 'bg-emerald-50 text-emerald-700 border border-emerald-200' },
  HIGH: { text: '高可信', className: 'bg-blue-50 text-blue-700 border border-blue-200' },
  UNVERIFIED: { text: '待验证', className: 'bg-slate-100 text-slate-600 border border-slate-200' },
};

const SOURCE_LABEL: Record<string, string> = {
  OFFICIAL_PARTNER: '官网伙伴名录',
  ANNOUNCEMENT: '公司公告/财报',
  HUDONGYI: '互动易回复',
  REPORT: '券商研报',
  JYS_CHAIN: '产业库公开线索',
  INTERVIEW: '调研纪要',
};

const DATA_SOURCE_LABEL: Record<string, string> = {
  akshare_em: '东财',
  tencent_qt: '腾讯行情',
  akshare_sina: '新浪财经',
  baostock: 'Baostock',
  manual: '人工录入',
};

export function StockDetailDrawer({
  themeSlug,
  themeName,
  layers,
  entityId,
  corePaths,
  nodeMap,
  isSyncingMarket = false,
  isSyncingFinancials = false,
  onSyncStockMarket,
  onSyncStockFinancials,
  onNotify,
  onEntityDeleted,
  onSwitchTheme,
  onClose,
  onSelectEntity,
}: StockDetailDrawerProps) {
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<DrawerTab>('profile');
  const [periodTab, setPeriodTab] = useState<FinancialPeriodTab>('QUARTER');
  const [isEditing, setIsEditing] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [confirmDelRelId, setConfirmDelRelId] = useState<number | null>(null);
  const [showAddRelation, setShowAddRelation] = useState(false);
  const [showFinOverride, setShowFinOverride] = useState(false);
  const [showExportMenu, setShowExportMenu] = useState(false);
  const [showExternalBoards, setShowExternalBoards] = useState(false);
  const [extRefreshNonce, setExtRefreshNonce] = useState(0);

  // Add-relation inline form state
  const [relDirection, setRelDirection] = useState<'OUT' | 'IN'>('OUT');
  const [relOtherId, setRelOtherId] = useState<string>('');
  const [relType, setRelType] = useState<RelationType>('DIRECT_SUPPLY');
  const [relLabel, setRelLabel] = useState('');
  const [relStrength, setRelStrength] = useState<'CORE' | 'NORMAL'>('NORMAL');

  // Reset transient sub-panels & tab to profile when switching entities (prevents unintended intel bursts)
  useEffect(() => {
    setActiveTab('profile');
    setIsEditing(false);
    setConfirmDelete(false);
    setConfirmDelRelId(null);
    setShowAddRelation(false);
    setShowFinOverride(false);
    setShowExportMenu(false);
    setShowExternalBoards(false);
    setExtRefreshNonce(0);
    setRelOtherId('');
    setRelLabel('');
  }, [entityId]);

  // Support Esc key to close active sub-panel first or close the detail drawer cleanly
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      if (isEditing) {
        setIsEditing(false);
        return;
      }
      if (showFinOverride) {
        setShowFinOverride(false);
        return;
      }
      if (showAddRelation) {
        setShowAddRelation(false);
        return;
      }
      if (confirmDelete) {
        setConfirmDelete(false);
        return;
      }
      onClose();
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isEditing, showFinOverride, showAddRelation, confirmDelete, onClose]);

  const { data, isLoading, error } = useQuery({
    queryKey: ['entity-detail', themeSlug, entityId],
    queryFn: () => fetchEntityDetail(themeSlug, entityId),
  });

  const { data: crossThemes, isFetching: isFetchingCrossThemes } = useQuery({
    queryKey: ['entity-cross-themes', entityId, showExternalBoards, extRefreshNonce],
    queryFn: () => fetchEntityCrossThemes(entityId, showExternalBoards, extRefreshNonce > 0),
    enabled: Boolean(data) && (activeTab === 'profile' || data?.entity_type !== 'A_SHARE'),
    placeholderData: (prev) => (prev && prev.entity_id === entityId ? prev : undefined),
    staleTime: 60_000,
  });

  const invalidateAll = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['theme-graph', themeSlug] }),
      queryClient.invalidateQueries({ queryKey: ['entity-detail', themeSlug, entityId] }),
      queryClient.invalidateQueries({ queryKey: ['themes'] }),
    ]);
  };

  const updateEntityMutation = useMutation({
    mutationFn: (payload: EntityUpdatePayload) => updateThemeEntity(themeSlug, entityId, payload),
    onSuccess: async () => {
      await invalidateAll();
      setIsEditing(false);
      onNotify?.('success', '标的投研档案已保存并持久化');
    },
    onError: (err) => {
      onNotify?.('error', `保存失败：${err instanceof Error ? err.message : '未知错误'}`);
    },
  });

  const deleteEntityMutation = useMutation({
    mutationFn: () => deleteThemeEntity(themeSlug, entityId),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['theme-graph', themeSlug] }),
        queryClient.invalidateQueries({ queryKey: ['themes'] }),
      ]);
      onNotify?.('success', '已从当前主题移除该标的（保留跨主题基础档案）');
      onEntityDeleted?.();
    },
    onError: (err) => {
      onNotify?.('error', `移除失败：${err instanceof Error ? err.message : '未知错误'}`);
    },
  });

  const acknowledgeHealthMutation = useMutation({
    mutationFn: () => patchEntityHealthStatus(themeSlug, entityId, 'VERIFIED_KEEP'),
    onSuccess: async (res) => {
      await invalidateAll();
      onNotify?.('success', res.message);
    },
    onError: (err) => {
      onNotify?.('error', `状态更新失败：${err instanceof Error ? err.message : '未知错误'}`);
    },
  });

  const createRelationMutation = useMutation({
    mutationFn: () => {
      const otherId = Number(relOtherId);
      const source_entity_id = relDirection === 'OUT' ? entityId : otherId;
      const target_entity_id = relDirection === 'OUT' ? otherId : entityId;
      return createThemeRelation(themeSlug, {
        source_entity_id,
        target_entity_id,
        relation_type: relType,
        edge_label: relLabel.trim() || '产业链协同',
        strength: relStrength,
      });
    },
    onSuccess: async () => {
      await invalidateAll();
      setShowAddRelation(false);
      setRelOtherId('');
      setRelLabel('');
      onNotify?.('success', '新增上下游关系边成功');
    },
    onError: (err) => {
      onNotify?.('error', `新增连线失败：${err instanceof Error ? err.message : '未知错误'}`);
    },
  });

  const deleteRelationMutation = useMutation({
    mutationFn: (relationId: number) => deleteThemeRelation(themeSlug, relationId),
    onSuccess: async () => {
      await invalidateAll();
      onNotify?.('success', '已删除指定关系连线');
    },
    onError: (err) => {
      onNotify?.('error', `删除连线失败：${err instanceof Error ? err.message : '未知错误'}`);
    },
  });

  const overrideFinancialMutation = useMutation({
    mutationFn: (payload: FinancialOverridePayload) => upsertManualFinancial(entityId, payload),
    onSuccess: async (saved) => {
      await queryClient.invalidateQueries({ queryKey: ['entity-detail', themeSlug, entityId] });
      setShowFinOverride(false);
      onNotify?.(
        'success',
        saved.manual_override
          ? `已保存并锁定 ${saved.report_period} 财务数据（自动同步将跳过）`
          : `已解锁 ${saved.report_period} 财务记录（下次同步可自动更新）`,
      );
    },
    onError: (err) => {
      onNotify?.('error', `财务更新失败：${err instanceof Error ? err.message : '未知错误'}`);
    },
  });

  const activeReports =
    periodTab === 'QUARTER' ? data?.financials_quarterly ?? [] : data?.financials_annual ?? [];
  const latestReport = activeReports.length > 0 ? activeReports[activeReports.length - 1] : null;
  const otherNodes = Array.from(nodeMap.values()).filter((n) => n.entity_id !== entityId);

  return (
    <aside
      data-testid="detail-drawer"
      className="fixed bottom-0 right-0 top-14 z-40 flex w-[440px] flex-col border-l border-slate-200/90 bg-white/96 shadow-drawer backdrop-blur-md"
    >
      {isLoading && (
        <div className="flex flex-1 items-center justify-center text-[13px] text-slate-400">
          正在加载投研档案...
        </div>
      )}

      {error && (
        <div className="p-6 text-[13px] text-red-600">
          加载详情失败：{error instanceof Error ? error.message : '未知错误'}
        </div>
      )}

      {data && (
        <>
          {/* 1. Drawer Header + Action Buttons */}
          <div className="shrink-0 border-b border-slate-100 px-5 py-4">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-[20px] font-bold tracking-tight text-ink-primary">
                    {data.name}
                  </h2>
                  {data.stock_code ? (
                    <span className="tabular-nums rounded bg-slate-100 px-1.5 py-0.5 text-[12px] font-semibold text-ink-secondary">
                      {data.stock_code}
                    </span>
                  ) : (
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-500">
                      {data.entity_type === 'CORE_ANCHOR' ? '核心生态锚点' : '非上市中继'}
                    </span>
                  )}
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-ink-secondary">
                  <Building2 className="h-3 w-3 text-slate-400" />
                  <span>{data.industry ?? '产业链核心主体'}</span>
                  <span className="text-slate-300">·</span>
                  <span>{data.sub_segment}</span>
                </div>
              </div>

              <div className="flex shrink-0 items-center gap-1">
                {!isEditing && (
                  <div className="relative">
                    <button
                      type="button"
                      data-testid="drawer-export-btn"
                      onClick={() => setShowExportMenu((v) => !v)}
                      onBlur={() => window.setTimeout(() => setShowExportMenu(false), 180)}
                      title="导出研报卡 PNG 或 Markdown"
                      className="inline-flex h-7 items-center gap-1 rounded-lg border border-slate-200 bg-white px-2 text-[11px] font-medium text-ink-secondary transition hover:border-blue-300 hover:text-blue-700"
                    >
                      <Download className="h-3 w-3" />
                      导出
                    </button>
                    {showExportMenu && (
                      <div
                        data-testid="drawer-export-menu"
                        className="absolute right-0 top-8 z-50 w-44 rounded-xl border border-slate-200 bg-white py-1 shadow-xl"
                      >
                        <button
                          type="button"
                          data-testid="export-entity-png-btn"
                          onMouseDown={(e) => {
                            e.preventDefault();
                            setShowExportMenu(false);
                            const ok = exportEntityCardPng(data, themeName);
                            onNotify?.(
                              ok ? 'success' : 'error',
                              ok ? `已导出「${data.name}」2x 高清研报卡 PNG` : '导出 PNG 失败',
                            );
                          }}
                          className="flex w-full items-center gap-2 px-3 py-1.5 text-left text-[11.5px] font-medium text-ink-primary hover:bg-slate-50"
                        >
                          <ImageIcon className="h-3.5 w-3.5 text-blue-600" />
                          研报卡 PNG (2x)
                        </button>
                        <button
                          type="button"
                          data-testid="export-entity-md-btn"
                          onMouseDown={(e) => {
                            e.preventDefault();
                            setShowExportMenu(false);
                            const md = buildEntityMarkdownReport(data, themeName);
                            downloadTextFile(
                              `${data.name}_${data.stock_code ?? 'entity'}_研报简报.md`,
                              md,
                              'text/markdown;charset=utf-8',
                            );
                            onNotify?.('success', `已导出「${data.name}」Markdown 研报简报`);
                          }}
                          className="flex w-full items-center gap-2 px-3 py-1.5 text-left text-[11.5px] font-medium text-ink-primary hover:bg-slate-50"
                        >
                          <FileText className="h-3.5 w-3.5 text-emerald-600" />
                          Markdown 研报简报
                        </button>
                      </div>
                    )}
                  </div>
                )}

                <button
                  type="button"
                  data-testid="drawer-edit-btn"
                  onClick={() => {
                    setIsEditing((v) => !v);
                    setConfirmDelete(false);
                  }}
                  title={isEditing ? '退出编辑' : '内联编辑该标的档案'}
                  className={[
                    'inline-flex h-7 items-center gap-1 rounded-lg border px-2 text-[11px] font-medium transition',
                    isEditing
                      ? 'border-blue-300 bg-blue-50 text-blue-700'
                      : 'border-slate-200 bg-white text-ink-secondary hover:border-blue-300 hover:text-blue-700',
                  ].join(' ')}
                >
                  <Pencil className="h-3 w-3" />
                  {isEditing ? '编辑中' : '编辑'}
                </button>

                {data.entity_type !== 'CORE_ANCHOR' && (
                  <button
                    type="button"
                    data-testid="drawer-delete-btn"
                    onClick={() => setConfirmDelete((v) => !v)}
                    title="从当前主题移除该标的"
                    className="rounded-lg p-1.5 text-slate-400 transition hover:bg-red-50 hover:text-red-600"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                )}

                <button
                  type="button"
                  data-testid="drawer-close-btn"
                  onClick={onClose}
                  title="关闭详情抽屉 (Esc)"
                  aria-label="关闭详情抽屉"
                  className="inline-flex items-center gap-1 rounded-lg px-1.5 py-1 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
                >
                  <kbd className="hidden rounded border border-slate-200 bg-slate-50 px-1 py-0.5 font-sans text-[10px] font-medium leading-none text-slate-400 sm:inline">
                    ESC
                  </kbd>
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            {/* Inline two-step delete confirmation */}
            {confirmDelete && (
              <div
                data-testid="delete-confirm-bar"
                className="mt-2.5 flex items-center justify-between gap-2 rounded-lg border border-red-200 bg-red-50/90 px-3 py-2 text-[11px] text-red-700"
              >
                <span>确认从当前主题移出「{data.name}」？（不影响其他主题与基础库）</span>
                <div className="flex shrink-0 items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => setConfirmDelete(false)}
                    className="rounded border border-slate-200 bg-white px-2 py-0.5 text-ink-secondary hover:bg-slate-50"
                  >
                    取消
                  </button>
                  <button
                    type="button"
                    data-testid="confirm-delete-entity-btn"
                    disabled={deleteEntityMutation.isPending}
                    onClick={() => deleteEntityMutation.mutate()}
                    className="rounded bg-red-600 px-2 py-0.5 font-semibold text-white hover:bg-red-700 disabled:opacity-60"
                  >
                    {deleteEntityMutation.isPending ? '移除中...' : '确认移出'}
                  </button>
                </div>
              </div>
            )}

            {!isEditing && (
              <>
                <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                      (TIER_LABEL[data.relation_tier] ?? TIER_LABEL.DIRECT).className
                    }`}
                  >
                    {(TIER_LABEL[data.relation_tier] ?? TIER_LABEL.DIRECT).text}
                  </span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                      (CRED_LABEL[data.credibility] ?? CRED_LABEL.HIGH).className
                    }`}
                  >
                    可信度：{(CRED_LABEL[data.credibility] ?? CRED_LABEL.HIGH).text}
                  </span>
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                    {data.layer_name.split('：')[0]}
                  </span>
                  {data.manual_fields && data.manual_fields.length > 0 && (
                    <button
                      type="button"
                      data-testid="manual-fields-lock-badge"
                      disabled={updateEntityMutation.isPending}
                      onClick={() => updateEntityMutation.mutate({ manual_fields: [] })}
                      title={`已人工锁定 ${data.manual_fields.length} 项定性字段（${data.manual_fields.join(', ')}），自动化/AI 不会覆写；点击解除锁定`}
                      className="inline-flex items-center gap-1 rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[10.5px] font-semibold text-amber-800 transition hover:bg-amber-100"
                    >
                      <Lock className="h-2.5 w-2.5" />
                      人工锁 ({data.manual_fields.length})
                      <Unlock className="ml-0.5 h-2.5 w-2.5 opacity-60" />
                    </button>
                  )}
                  {data.health_status === 'VERIFIED_KEEP' && (
                    <span
                      title="已人工确认常驻有效，后续拓扑刷新免除失活打扰"
                      className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[10.5px] font-semibold text-emerald-800"
                    >
                      <ShieldCheck className="h-2.5 w-2.5" />
                      常驻有效
                    </span>
                  )}
                </div>

                {(data.health_status === 'STALE' || data.health_status === 'WATCH') && (
                  <div
                    data-testid="drawer-health-alert"
                    className="mt-2.5 flex items-center justify-between gap-2 rounded-xl border border-amber-200/90 bg-amber-50/85 px-3 py-2 text-[11.5px] text-amber-900"
                  >
                    <div className="flex min-w-0 items-start gap-1.5">
                      <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
                      <div className="min-w-0 leading-snug">
                        <span className="font-semibold">
                          {data.health_status === 'STALE' ? '疑似失活待复核：' : '关联度关注提示：'}
                        </span>
                        <span>
                          {data.health_reasons && data.health_reasons.length > 0
                            ? data.health_reasons.join(' · ')
                            : '建议核实最新定期报告或互动易进展'}
                        </span>
                      </div>
                    </div>
                    <button
                      type="button"
                      data-testid="confirm-entity-keep-btn"
                      disabled={acknowledgeHealthMutation.isPending}
                      onClick={() => acknowledgeHealthMutation.mutate()}
                      className="shrink-0 rounded-lg border border-amber-300 bg-white px-2.5 py-1 text-[11px] font-semibold text-amber-900 shadow-2xs transition hover:bg-amber-100 disabled:opacity-50"
                    >
                      {acknowledgeHealthMutation.isPending ? '保存中...' : '确认常驻有效'}
                    </button>
                  </div>
                )}

                {/* Live Valuation Strip for A-Share Entities */}
                {data.entity_type === 'A_SHARE' && (
                  <div
                    data-testid="market-valuation-strip"
                    className="mt-3 rounded-xl border border-slate-200/80 bg-slate-50/85 px-3 py-2.5"
                  >
                    {data.market ? (
                      <>
                        <div className="flex items-center justify-between gap-2">
                          <div className="flex items-baseline gap-2">
                            <span className="tabular-nums text-[18px] font-bold tracking-tight text-ink-primary">
                              ¥{formatPrice(data.market.close_price)}
                            </span>
                            <span
                              className={`tabular-nums rounded-md px-1.5 py-0.5 text-[11px] font-semibold ${getAsharePillClass(
                                data.market.pct_chg,
                              )}`}
                            >
                              {formatPercent(data.market.pct_chg, true)}
                            </span>
                          </div>
                          <div className="flex items-center gap-1.5 text-[10px] text-slate-400">
                            {data.market.is_stale && (
                              <span
                                title="最近一次同步未命中实时源，当前展示历史缓存快照"
                                className="rounded bg-amber-100 px-1 py-[1px] text-[10px] font-semibold text-amber-800"
                              >
                                滞后
                              </span>
                            )}
                            {data.market.fallback_from && (
                              <span
                                title={`主源 ${data.market.fallback_from} 异常，已自动降级至 ${
                                  DATA_SOURCE_LABEL[data.market.data_source] ?? data.market.data_source
                                }`}
                                className="rounded bg-slate-200/80 px-1 py-[1px] text-[10px] font-medium text-slate-600"
                              >
                                已降级
                              </span>
                            )}
                            <span className="tabular-nums" title={data.market.provider_timestamp ?? data.market.trade_date}>
                              {data.market.trade_date} ·{' '}
                              {DATA_SOURCE_LABEL[data.market.data_source] ?? data.market.data_source}
                            </span>
                            {data.stock_code && onSyncStockMarket && (
                              <button
                                type="button"
                                disabled={isSyncingMarket}
                                onClick={() => onSyncStockMarket(data.stock_code!)}
                                title="刷新该股最新行情与估值"
                                className="rounded p-0.5 text-slate-400 transition hover:bg-white hover:text-blue-600 disabled:opacity-50"
                              >
                                <RefreshCw className={`h-3 w-3 ${isSyncingMarket ? 'animate-spin' : ''}`} />
                              </button>
                            )}
                          </div>
                        </div>

                        <div className="mt-2 grid grid-cols-3 gap-2 border-t border-slate-200/70 pt-2">
                          <div>
                            <div className="text-[10px] text-slate-400">总市值</div>
                            <div className="tabular-nums text-[12px] font-semibold text-ink-primary">
                              {formatYuanYi(data.market.total_mv)}
                            </div>
                          </div>
                          <div
                            title={
                              data.market.pe_ttm === null
                                ? '亏损或暂无有效市盈率（已按投研规范清洗为空，不展示负 PE）'
                                : '动态市盈率 PE(TTM)'
                            }
                          >
                            <div className="text-[10px] text-slate-400">PE (TTM)</div>
                            <div className="tabular-nums text-[12px] font-semibold text-ink-primary">
                              {formatMultiple(data.market.pe_ttm)}
                            </div>
                          </div>
                          <div
                            title={
                              data.market.pb === null ? '暂无有效市净率数据' : '市净率 PB'
                            }
                          >
                            <div className="text-[10px] text-slate-400">市净率 PB</div>
                            <div className="tabular-nums text-[12px] font-semibold text-ink-primary">
                              {formatMultiple(data.market.pb)}
                            </div>
                          </div>
                        </div>

                        {(data.market.turnover_rate != null ||
                          data.market.amount != null ||
                          data.market.circ_mv != null) && (
                          <div className="mt-2 grid grid-cols-3 gap-2 border-t border-slate-200/60 pt-2">
                            <div>
                              <div className="text-[10px] text-slate-400">换手率</div>
                              <div className="tabular-nums text-[11.5px] font-medium text-ink-secondary">
                                {formatPercent(data.market.turnover_rate ?? null, false)}
                              </div>
                            </div>
                            <div>
                              <div className="text-[10px] text-slate-400">成交额</div>
                              <div className="tabular-nums text-[11.5px] font-medium text-ink-secondary">
                                {formatYuanYi(data.market.amount ?? null)}
                              </div>
                            </div>
                            <div>
                              <div className="text-[10px] text-slate-400">流通市值</div>
                              <div className="tabular-nums text-[11.5px] font-medium text-ink-secondary">
                                {formatYuanYi(data.market.circ_mv ?? null)}
                              </div>
                            </div>
                          </div>
                        )}
                      </>
                    ) : (
                      <div className="flex items-center justify-between gap-2 text-[11px] text-slate-500">
                        <span>尚未拉取该标的实时行情与估值</span>
                        {data.stock_code && onSyncStockMarket && (
                          <button
                            type="button"
                            disabled={isSyncingMarket}
                            onClick={() => onSyncStockMarket(data.stock_code!)}
                            className="inline-flex items-center gap-1 rounded-md border border-blue-200 bg-white px-2 py-0.5 text-[11px] font-medium text-blue-700 hover:bg-blue-50 disabled:opacity-60"
                          >
                            <RefreshCw className={`h-3 w-3 ${isSyncingMarket ? 'animate-spin' : ''}`} />
                            {isSyncingMarket ? '同步中...' : '同步行情'}
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                )}
              </>
            )}
          </div>

          {/* 3-Tab Editorial Segmented Navigation for A-Share Entities */}
          {!isEditing && data.entity_type === 'A_SHARE' && (
            <div
              data-testid="drawer-tab-bar"
              className="shrink-0 border-b border-slate-100 bg-slate-50/70 px-5 py-2"
            >
              <div className="grid grid-cols-3 gap-1 rounded-lg border border-slate-200/80 bg-slate-100/80 p-0.5">
                {(
                  [
                    { id: 'profile', label: '产业链档案', count: data.evidences.length },
                    { id: 'financials', label: '财务与预期', count: null },
                    { id: 'intel', label: '研报与披露', count: null },
                  ] as const
                ).map((tab) => {
                  const active = activeTab === tab.id;
                  return (
                    <button
                      key={tab.id}
                      type="button"
                      data-testid={`drawer-tab-${tab.id}`}
                      onClick={() => setActiveTab(tab.id)}
                      className={[
                        'inline-flex items-center justify-center gap-1 rounded-md px-2 py-1.5 text-[11.5px] font-semibold transition',
                        active
                          ? 'bg-white text-ink-primary shadow-xs'
                          : 'text-ink-secondary hover:text-ink-primary',
                      ].join(' ')}
                    >
                      <span>{tab.label}</span>
                      {tab.count !== null && tab.count > 0 && (
                        <span className="tabular-nums rounded-full bg-slate-100 px-1.5 py-[1px] text-[10px] font-medium text-slate-500">
                          {tab.count}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* Inline Edit Mode vs Read Mode */}
          {isEditing ? (
            <EntityEditForm
              detail={data}
              themeName={themeName}
              layers={layers}
              isSaving={updateEntityMutation.isPending}
              errorMessage={
                updateEntityMutation.error instanceof Error ? updateEntityMutation.error.message : null
              }
              onCancel={() => setIsEditing(false)}
              onSave={(payload) => updateEntityMutation.mutate(payload)}
            />
          ) : (
            <div className="editorial-scroll flex-1 space-y-4 overflow-y-auto px-5 py-4">
              {/* TAB 1: Supply-Chain Research Profile */}
              {(activeTab === 'profile' || data.entity_type !== 'A_SHARE') && (
                <>
              {/* Chain & Segment Status Standing Card */}
              {data.entity_type === 'A_SHARE' && (
                <section
                  data-testid="status-standing-card"
                  className="rounded-xl border border-blue-100/90 bg-gradient-to-r from-[#F8FAFF] to-white p-3.5 shadow-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 text-[12px] font-semibold text-ink-primary">
                      {data.status_tier === 'CORE_LEADER' ? (
                        <Crown className="h-3.5 w-3.5 text-amber-500" />
                      ) : (
                        <Award className="h-3.5 w-3.5 text-blue-600" />
                      )}
                      板块与赛道身位
                    </div>
                    <span
                      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
                        (STATUS_LABEL[data.status_tier] ?? STATUS_LABEL.KEY_PLAYER).badgeClass
                      }`}
                    >
                      {(STATUS_LABEL[data.status_tier] ?? STATUS_LABEL.KEY_PLAYER).text}
                      <span className="tracking-tighter">
                        {(STATUS_LABEL[data.status_tier] ?? STATUS_LABEL.KEY_PLAYER).dots}
                      </span>
                    </span>
                  </div>

                  <div className="mt-2.5 grid grid-cols-3 gap-2">
                    <div className="rounded-lg border border-slate-200/75 bg-white px-2.5 py-1.5">
                      <div className="text-[10px] text-slate-400">赛道内顺位</div>
                      <div className="tabular-nums mt-0.5 text-[13px] font-bold text-ink-primary">
                        第 {data.segment_rank}
                        <span className="text-[11px] font-normal text-slate-400"> / {data.segment_total} 位</span>
                      </div>
                    </div>
                    <div className="rounded-lg border border-slate-200/75 bg-white px-2.5 py-1.5">
                      <div className="text-[10px] text-slate-400">所属层级体量</div>
                      <div className="tabular-nums mt-0.5 text-[13px] font-bold text-ink-primary">
                        {data.layer_name.split('：')[0]}
                        <span className="text-[11px] font-normal text-slate-400"> · {data.layer_total} 家</span>
                      </div>
                    </div>
                    <div className="rounded-lg border border-slate-200/75 bg-white px-2.5 py-1.5">
                      <div className="text-[10px] text-slate-400">链内定位</div>
                      <div className="mt-0.5 text-[12px] font-semibold text-blue-700">
                        {(STATUS_LABEL[data.status_tier] ?? STATUS_LABEL.KEY_PLAYER).text}
                      </div>
                    </div>
                  </div>
                </section>
              )}

              {/* Cross-Theme Membership & On-Demand External Concept Lookup */}
              {crossThemes && (
                <section
                  data-testid="cross-themes-section"
                  className="rounded-xl border border-slate-200/80 bg-white p-3.5 shadow-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 text-[12px] font-semibold text-ink-primary">
                      <Layers className="h-3.5 w-3.5 text-blue-600" />
                      跨主题收录与外部概念
                      <span className="tabular-nums rounded-full bg-slate-100 px-1.5 py-[1px] text-[10px] font-medium text-slate-600">
                        {crossThemes.local_themes.length} 主题
                      </span>
                    </div>
                    {data.entity_type === 'A_SHARE' && !showExternalBoards && (
                      <button
                        type="button"
                        data-testid="load-external-boards-btn"
                        onClick={() => setShowExternalBoards(true)}
                        className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10.5px] font-medium text-ink-secondary transition hover:border-blue-300 hover:bg-blue-50/50 hover:text-blue-700"
                      >
                        <Compass className="h-3 w-3 text-blue-600" />
                        查看所属外部概念
                      </button>
                    )}
                    {data.entity_type === 'A_SHARE' && showExternalBoards && (
                      <button
                        type="button"
                        disabled={isFetchingCrossThemes}
                        onClick={() => setExtRefreshNonce((n) => n + 1)}
                        title="强制刷新该股外部概念板块"
                        className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[10.5px] font-medium text-ink-secondary transition hover:border-blue-300 hover:text-blue-700 disabled:opacity-50"
                      >
                        <RefreshCw className={`h-2.5 w-2.5 ${isFetchingCrossThemes ? 'animate-spin' : ''}`} />
                        刷新概念
                      </button>
                    )}
                  </div>

                  {/* Local theme memberships (pure SQLite, zero external network) */}
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {crossThemes.local_themes.map((m) => {
                      const isCurrent = m.theme_slug === themeSlug;
                      return (
                        <button
                          key={m.theme_slug}
                          type="button"
                          data-testid={`cross-theme-pill-${m.theme_slug}`}
                          disabled={isCurrent || !onSwitchTheme}
                          onClick={() => {
                            if (!isCurrent) onSwitchTheme?.(m.theme_slug);
                          }}
                          title={
                            isCurrent
                              ? `当前所在主题 · ${m.sub_segment}`
                              : `点击跳转至「${m.theme_name}」(${m.sub_segment})`
                          }
                          className={[
                            'inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] transition',
                            isCurrent
                              ? 'cursor-default border-blue-200 bg-blue-50/80 font-semibold text-blue-800'
                              : 'border-slate-200 bg-slate-50/80 font-medium text-ink-primary hover:border-blue-300 hover:bg-blue-50/50 hover:text-blue-700',
                          ].join(' ')}
                        >
                          <span>{m.theme_name}</span>
                          <span className="text-[10px] text-slate-400">· {m.sub_segment}</span>
                          {isCurrent && (
                            <span className="rounded bg-blue-600 px-1 py-[0.5px] text-[9.5px] font-semibold text-white">
                              当前
                            </span>
                          )}
                        </button>
                      );
                    })}
                  </div>

                  {/* Lazy-loaded external Eastmoney spt=3 concept boards */}
                  {showExternalBoards && data.entity_type === 'A_SHARE' && (
                    <div
                      data-testid="external-boards-panel"
                      className="mt-2.5 border-t border-slate-100 pt-2.5"
                    >
                      <div className="mb-1.5 flex items-center justify-between text-[10.5px] text-slate-400">
                        <span>所属有效概念板块（已过滤宽基/风格伪概念）</span>
                        {crossThemes.external_from_cache && (
                          <span className="rounded bg-slate-100 px-1.5 py-[1px] text-[10px] text-slate-500">
                            {crossThemes.external_status === 'STALE_CACHE' ? '滞后缓存' : '缓存命中'}
                          </span>
                        )}
                      </div>

                      {isFetchingCrossThemes && crossThemes.external_status === 'SKIPPED' ? (
                        <div className="flex items-center gap-1.5 py-1 text-[11px] text-slate-400">
                          <Loader2 className="h-3 w-3 animate-spin text-blue-600" />
                          正在按需反查所属概念...
                        </div>
                      ) : crossThemes.external_boards.length > 0 ? (
                        <div className="flex flex-wrap gap-1.5">
                          {crossThemes.external_boards.slice(0, 14).map((b) => {
                            const hasLocal = Boolean(b.existing_theme_slug);
                            const isCurrent = b.existing_theme_slug === themeSlug;
                            return hasLocal && !isCurrent && onSwitchTheme ? (
                              <button
                                key={b.board_code}
                                type="button"
                                onClick={() => onSwitchTheme(b.existing_theme_slug!)}
                                className="inline-flex items-center gap-1 rounded-md border border-blue-200 bg-blue-50/70 px-2 py-0.5 text-[10.5px] font-medium text-blue-700 transition hover:bg-blue-100/70"
                              >
                                <span>{b.board_name}</span>
                                <span className="text-[9.5px] font-semibold text-blue-600">→跳转</span>
                              </button>
                            ) : (
                              <span
                                key={b.board_code}
                                className="inline-flex items-center gap-1 rounded-md border border-slate-200/80 bg-slate-50 px-2 py-0.5 text-[10.5px] text-ink-secondary"
                              >
                                <span>{b.board_name}</span>
                                {b.change_pct !== null && (
                                  <span
                                    className={`tabular-nums text-[10px] font-medium ${getAshareDeltaClass(
                                      b.change_pct,
                                    )}`}
                                  >
                                    {formatPercent(b.change_pct, true, 1)}
                                  </span>
                                )}
                              </span>
                            );
                          })}
                        </div>
                      ) : (
                        <div className="text-[11px] text-slate-400">
                          {crossThemes.external_warning || '暂未查询到有效外部概念板块'}
                        </div>
                      )}
                    </div>
                  )}
                </section>
              )}

              {/* 2. Penetration Path & Neighbors (+ Inline Relation CRUD) */}
              <section className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-3.5">
                <div className="mb-2 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 text-[12px] font-semibold text-ink-primary">
                    <GitBranch className="h-3.5 w-3.5 text-blue-600" />
                    {themeName}穿透路径与上下游关联
                  </div>
                  <button
                    type="button"
                    data-testid="toggle-add-relation-btn"
                    onClick={() => setShowAddRelation((v) => !v)}
                    className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[11px] font-medium text-ink-secondary transition hover:border-blue-300 hover:text-blue-700"
                  >
                    <Link2 className="h-3 w-3" />
                    {showAddRelation ? '收起' : '新增连线'}
                  </button>
                </div>

                {showAddRelation && (
                  <form
                    data-testid="add-relation-form"
                    onSubmit={(e) => {
                      e.preventDefault();
                      if (!relOtherId) return;
                      createRelationMutation.mutate();
                    }}
                    className="mb-3 space-y-2 rounded-lg border border-blue-200/80 bg-white p-2.5 text-[11px]"
                  >
                    <div className="grid grid-cols-2 gap-2">
                      <select
                        value={relDirection}
                        onChange={(e) => setRelDirection(e.target.value as 'OUT' | 'IN')}
                        className="h-7 rounded-md border border-slate-200 bg-slate-50 px-2 text-[11px]"
                      >
                        <option value="OUT">{data.name} → 目标节点</option>
                        <option value="IN">来源节点 → {data.name}</option>
                      </select>
                      <select
                        data-testid="relation-target-select"
                        value={relOtherId}
                        onChange={(e) => setRelOtherId(e.target.value)}
                        required
                        className="h-7 rounded-md border border-slate-200 bg-white px-2 text-[11px]"
                      >
                        <option value="">选择关联节点...</option>
                        {otherNodes.map((n) => (
                          <option key={n.entity_id} value={n.entity_id}>
                            {n.name} {n.stock_code ? `(${n.stock_code})` : ''}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="grid grid-cols-3 gap-2">
                      <select
                        value={relType}
                        onChange={(e) => setRelType(e.target.value as RelationType)}
                        className="h-7 rounded-md border border-slate-200 bg-white px-1.5 text-[11px]"
                      >
                        <option value="DIRECT_SUPPLY">直接供应</option>
                        <option value="INDIRECT_SUPPLY">二级间接</option>
                        <option value="EQUITY">股权参股</option>
                        <option value="ECOSYSTEM">生态合作</option>
                      </select>
                      <input
                        data-testid="relation-label-input"
                        type="text"
                        value={relLabel}
                        onChange={(e) => setRelLabel(e.target.value)}
                        placeholder="供货品类标签"
                        className="h-7 rounded-md border border-slate-200 px-2 text-[11px]"
                      />
                      <select
                        value={relStrength}
                        onChange={(e) => setRelStrength(e.target.value as 'CORE' | 'NORMAL')}
                        className="h-7 rounded-md border border-slate-200 bg-white px-1.5 text-[11px]"
                      >
                        <option value="NORMAL">常规边</option>
                        <option value="CORE">核心主干</option>
                      </select>
                    </div>
                    <div className="flex justify-end gap-1.5">
                      <button
                        type="button"
                        onClick={() => setShowAddRelation(false)}
                        className="rounded border border-slate-200 px-2 py-0.5 text-ink-secondary hover:bg-slate-50"
                      >
                        取消
                      </button>
                      <button
                        type="submit"
                        data-testid="submit-relation-btn"
                        disabled={!relOtherId || createRelationMutation.isPending}
                        className="inline-flex items-center gap-1 rounded bg-blue-600 px-2.5 py-0.5 font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
                      >
                        <Plus className="h-3 w-3" />
                        添加
                      </button>
                    </div>
                  </form>
                )}

                {corePaths.length > 0 && (
                  <div className="mb-3 space-y-1.5">
                    {corePaths.slice(0, 3).map((pathIds, idx) => (
                      <div
                        key={idx}
                        className="flex flex-wrap items-center gap-1 rounded-lg bg-white px-2.5 py-1.5 text-[11px] text-ink-primary shadow-xs ring-1 ring-slate-200/70"
                      >
                        {pathIds.map((nid, stepIdx) => {
                          const node = nodeMap.get(nid);
                          const isSelf = nid === data.entity_id;
                          return (
                            <span key={`${idx}-${nid}`} className="inline-flex items-center gap-1">
                              {stepIdx > 0 && <ArrowRight className="h-3 w-3 text-slate-400" />}
                              <button
                                type="button"
                                onClick={() => onSelectEntity(nid)}
                                className={
                                  isSelf
                                    ? 'font-semibold text-blue-700'
                                    : 'font-medium text-ink-secondary hover:text-blue-600 hover:underline'
                                }
                              >
                                {node?.name ?? `#${nid}`}
                              </button>
                            </span>
                          );
                        })}
                      </div>
                    ))}
                  </div>
                )}

                {data.neighbors.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {data.neighbors.map((nb) => (
                      <div
                        key={`${nb.relation_id}-${nb.direction}`}
                        className="inline-flex items-center rounded-full border border-slate-200 bg-white pl-2.5 pr-1 py-0.5 text-[11px] text-ink-secondary transition hover:border-blue-300"
                      >
                        <button
                          type="button"
                          onClick={() => onSelectEntity(nb.entity_id)}
                          className="inline-flex items-center gap-1.5 py-0.5 hover:text-blue-700"
                        >
                          <span className="text-[10px] text-slate-400">
                            {nb.direction === 'UPSTREAM' ? '上游' : '下游'}
                          </span>
                          <span className="font-medium text-ink-primary">{nb.name}</span>
                          <span className="text-[10px] text-slate-400">· {nb.edge_label}</span>
                        </button>
                        {confirmDelRelId === nb.relation_id ? (
                          <button
                            type="button"
                            data-testid={`confirm-delete-relation-${nb.relation_id}`}
                            disabled={deleteRelationMutation.isPending}
                            onClick={() => {
                              setConfirmDelRelId(null);
                              deleteRelationMutation.mutate(nb.relation_id);
                            }}
                            onBlur={() => setConfirmDelRelId(null)}
                            className="ml-1 rounded-full bg-red-600 px-1.5 py-0.5 text-[10px] font-semibold text-white transition hover:bg-red-700"
                          >
                            确认删?
                          </button>
                        ) : (
                          <button
                            type="button"
                            data-testid={`delete-relation-${nb.relation_id}`}
                            disabled={deleteRelationMutation.isPending}
                            onClick={() => setConfirmDelRelId(nb.relation_id)}
                            title={`删除与 ${nb.name} 的此条连线`}
                            className="ml-1 rounded-full p-0.5 text-slate-300 transition hover:bg-red-50 hover:text-red-600"
                          >
                            <X className="h-3 w-3" />
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </section>

              {/* 3. Supplied Products & Market Share */}
              {data.products.length > 0 && (
                <section>
                  <div className="mb-2 flex items-center gap-1.5 text-[12px] font-semibold text-ink-primary">
                    <Package className="h-3.5 w-3.5 text-blue-600" />
                    供应产品与市场份额
                  </div>
                  <div className="space-y-2.5">
                    {data.products.map((prod) => (
                      <div
                        key={prod.id}
                        className="rounded-xl border border-slate-200/85 bg-white p-3.5 shadow-card"
                      >
                        <div className="text-[13px] font-semibold text-ink-primary">
                          {prod.product_name}
                        </div>
                        <div className="mt-1.5 grid grid-cols-1 gap-1 text-[11px] text-ink-secondary">
                          <div>
                            <span className="text-slate-400">交付对象：</span>
                            <span>{prod.target_customer}</span>
                          </div>
                          <div>
                            <span className="text-slate-400">份额/地位：</span>
                            <span className="font-medium text-blue-700">{prod.market_share}</span>
                          </div>
                        </div>
                        <p className="mt-2 text-[12px] leading-relaxed text-ink-secondary">
                          {prod.description}
                        </p>
                      </div>
                    ))}
                  </div>
                  {data.revenue_exposure && (
                    <div className="mt-2 rounded-lg bg-blue-50/60 px-3 py-2 text-[11px] leading-relaxed text-slate-700">
                      <span className="font-semibold text-blue-800">本链业务敞口：</span>
                      {data.revenue_exposure}
                    </div>
                  )}
                </section>
              )}

              {/* 4. Tech Barrier & Moat */}
              <section>
                <div className="mb-2 flex items-center gap-1.5 text-[12px] font-semibold text-ink-primary">
                  <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                  技术壁垒与护城河
                </div>
                {data.moat_tags.length > 0 && (
                  <div className="mb-2 flex flex-wrap gap-1.5">
                    {data.moat_tags.map((tag) => (
                      <span
                        key={tag}
                        className="rounded-md border border-emerald-200/80 bg-emerald-50/70 px-2 py-0.5 text-[11px] font-medium text-emerald-800"
                      >
                        {tag}
                      </span>
                    ))}
                  </div>
                )}
                <p
                  data-testid="tech-barrier-text"
                  className="rounded-xl border border-slate-200/75 bg-white p-3.5 text-[12px] leading-relaxed text-ink-secondary"
                >
                  {data.tech_barrier_md}
                </p>
              </section>

              {/* 6. Evidences with Freshness Decay Badges */}
              {data.evidences.length > 0 && (
                <section data-testid="evidences-section">
                  <div className="mb-2 flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 text-[12px] font-semibold text-ink-primary">
                      <BookOpen className="h-3.5 w-3.5 text-slate-600" />
                      可溯源研究证据（{data.evidences.length}）
                    </div>
                    {data.entity_type === 'A_SHARE' && (
                      <button
                        type="button"
                        onClick={() => setActiveTab('intel')}
                        className="text-[10.5px] font-medium text-blue-600 hover:underline"
                      >
                        + 从券商研报采纳
                      </button>
                    )}
                  </div>
                  <div className="space-y-2">
                    {data.evidences.map((ev) => {
                      const fresh = getFreshnessMeta(ev.freshness, ev.age_days);
                      return (
                        <div
                          key={ev.id}
                          className="rounded-xl border border-slate-200/80 bg-white p-3 text-[11px]"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="inline-flex items-center gap-1 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-600">
                                <Sparkles className="h-2.5 w-2.5 text-blue-600" />
                                {SOURCE_LABEL[ev.source_type] ?? ev.source_type}
                              </span>
                              <span
                                data-testid={`evidence-freshness-${ev.id}`}
                                title={fresh.tooltip}
                                className={`tabular-nums rounded-full border px-1.5 py-[1px] text-[10px] font-medium ${fresh.className}`}
                              >
                                {fresh.label}
                              </span>
                            </div>
                            <div className="flex shrink-0 items-center gap-2">
                              {ev.published_date && (
                                <span className="tabular-nums text-[10px] text-slate-400">
                                  {ev.published_date}
                                </span>
                              )}
                              {ev.url && (
                                <a
                                  href={ev.url}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="inline-flex items-center gap-0.5 text-[10px] font-medium text-blue-600 hover:underline"
                                >
                                  原文
                                  <ExternalLink className="h-2.5 w-2.5" />
                                </a>
                              )}
                            </div>
                          </div>
                          <div className="mt-1.5 font-semibold text-ink-primary">{ev.title}</div>
                          <p className="mt-1 leading-relaxed text-ink-secondary">{ev.excerpt}</p>
                        </div>
                      );
                    })}
                  </div>
                </section>
              )}

              {/* Investment Thesis & 1M/3M/6M Anti-Lookahead Review (A-Share) */}
              {data.entity_type === 'A_SHARE' && (
                <ThesisReviewSection
                  themeSlug={themeSlug}
                  entityId={entityId}
                  entityName={data.name}
                  latestClose={data.market?.close_price}
                  onNotify={onNotify}
                />
              )}
                </>
              )}

              {/* TAB 2: Fundamentals, ECharts 4Q/3Y & Consensus Preview (A-Share) */}
              {activeTab === 'financials' && data.entity_type === 'A_SHARE' && (
                <>
                <section data-testid="fundamentals-section" className="space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 text-[12px] font-semibold text-ink-primary">
                      <BarChart3 className="h-3.5 w-3.5 text-blue-600" />
                      基本面核心指标与财务趋势
                    </div>
                    <div className="flex items-center gap-1.5">
                      {latestReport && (
                        <span className="tabular-nums rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600">
                          {periodTab === 'QUARTER' ? '单季' : '年报'} {latestReport.report_period}
                        </span>
                      )}
                      <button
                        type="button"
                        data-testid="toggle-fin-override-btn"
                        onClick={() => setShowFinOverride((v) => !v)}
                        title="手动补录或锁定财务数据，防自动同步覆盖"
                        className={[
                          'inline-flex items-center gap-1 rounded-md border px-1.5 py-0.5 text-[10px] font-medium transition',
                          showFinOverride
                            ? 'border-amber-300 bg-amber-50 text-amber-800'
                            : 'border-slate-200 bg-white text-ink-secondary hover:border-amber-300 hover:text-amber-700',
                        ].join(' ')}
                      >
                        <Lock className="h-2.5 w-2.5" />
                        补录/锁定
                      </button>
                      {data.stock_code && onSyncStockFinancials && (
                        <button
                          type="button"
                          disabled={isSyncingFinancials}
                          onClick={() => onSyncStockFinancials(data.stock_code!)}
                          title="同步该标的近 4 季及近 3 年财报"
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-1.5 py-0.5 text-[10px] font-medium text-ink-secondary transition hover:border-blue-300 hover:text-blue-700 disabled:opacity-50"
                        >
                          <RefreshCw className={`h-2.5 w-2.5 ${isSyncingFinancials ? 'animate-spin' : ''}`} />
                          刷新
                        </button>
                      )}
                    </div>
                  </div>

                  {showFinOverride && (
                    <FinancialOverridePanel
                      key={`${entityId}-${periodTab}`}
                      reports={activeReports}
                      periodType={periodTab}
                      isSaving={overrideFinancialMutation.isPending}
                      errorMessage={
                        overrideFinancialMutation.error instanceof Error
                          ? overrideFinancialMutation.error.message
                          : null
                      }
                      onSave={(payload) => overrideFinancialMutation.mutate(payload)}
                      onClose={() => setShowFinOverride(false)}
                    />
                  )}

                  {/* 6-Cell Latest-Period Metrics Grid */}
                  {latestReport && (
                    <div
                      data-testid="fundamentals-kpi-grid"
                      className="grid grid-cols-3 gap-2"
                    >
                      <div className="rounded-lg border border-slate-200/80 bg-white px-2.5 py-2">
                        <div className="text-[10px] text-slate-400">营业收入</div>
                        <div className="tabular-nums mt-0.5 text-[13px] font-bold text-ink-primary">
                          {formatYuanYi(latestReport.revenue)}
                        </div>
                        <div
                          className={`tabular-nums text-[10px] font-medium ${getAshareDeltaClass(
                            latestReport.revenue_yoy,
                          )}`}
                        >
                          同比 {formatPercent(latestReport.revenue_yoy, true, 1)}
                        </div>
                      </div>

                      <div className="rounded-lg border border-slate-200/80 bg-white px-2.5 py-2">
                        <div className="text-[10px] text-slate-400">归母净利润</div>
                        <div className="tabular-nums mt-0.5 text-[13px] font-bold text-ink-primary">
                          {formatYuanYi(latestReport.net_profit)}
                        </div>
                        <div
                          className={`tabular-nums text-[10px] font-medium ${getAshareDeltaClass(
                            latestReport.net_profit_yoy,
                          )}`}
                        >
                          同比 {formatPercent(latestReport.net_profit_yoy, true, 1)}
                        </div>
                      </div>

                      <div className="rounded-lg border border-slate-200/80 bg-white px-2.5 py-2">
                        <div className="text-[10px] text-slate-400">销售毛利率</div>
                        <div className="tabular-nums mt-0.5 text-[13px] font-bold text-ink-primary">
                          {formatPercent(latestReport.gross_margin, false, 1)}
                        </div>
                        <div className="text-[10px] text-slate-400">盈利质量</div>
                      </div>

                      <div className="rounded-lg border border-slate-200/80 bg-white px-2.5 py-2">
                        <div className="text-[10px] text-slate-400">销售净利率</div>
                        <div className="tabular-nums mt-0.5 text-[13px] font-bold text-ink-primary">
                          {formatPercent(latestReport.net_margin, false, 1)}
                        </div>
                        <div className="text-[10px] text-slate-400">净利水平</div>
                      </div>

                      <div
                        title={
                          latestReport.rd_ratio === null
                            ? '该报告期未单独披露研发费用或暂无数据'
                            : '研发费用占营业收入比例'
                        }
                        className="rounded-lg border border-slate-200/80 bg-white px-2.5 py-2"
                      >
                        <div className="text-[10px] text-slate-400">研发费用率</div>
                        <div className="tabular-nums mt-0.5 text-[13px] font-bold text-ink-primary">
                          {formatPercent(latestReport.rd_ratio, false, 2)}
                        </div>
                        <div className="text-[10px] text-slate-400">技术投入</div>
                      </div>

                      <div
                        title={latestReport.roe === null ? '该报告期暂无 ROE 数据' : '净资产收益率 ROE'}
                        className="rounded-lg border border-slate-200/80 bg-white px-2.5 py-2"
                      >
                        <div className="text-[10px] text-slate-400">ROE</div>
                        <div className="tabular-nums mt-0.5 text-[13px] font-bold text-ink-primary">
                          {formatPercent(latestReport.roe, false, 2)}
                        </div>
                        <div className="text-[10px] text-slate-400">资本回报</div>
                      </div>
                    </div>
                  )}

                  {/* ECharts 4Q / 3Y Mini Bar Chart */}
                  <FinancialMiniChart
                    reports={activeReports}
                    periodTab={periodTab}
                    onPeriodTabChange={setPeriodTab}
                    stockCode={data.stock_code}
                    isSyncing={isSyncingFinancials}
                    onSyncStockFinancials={onSyncStockFinancials}
                  />
                </section>

                {/* Lazy-loaded Consensus EPS + Earnings Preview + Dividends */}
                <ConsensusAndPreviewSection entityId={entityId} enabled={activeTab === 'financials'} />
                </>
              )}

              {/* TAB 3: Lazy-Loaded Broker Reports, News, Disclosures & Pre-ST Risk */}
              {activeTab === 'intel' && data.entity_type === 'A_SHARE' && (
                <IntelResearchTab
                  themeSlug={themeSlug}
                  entityId={entityId}
                  existingEvidences={data.evidences}
                  onNotify={onNotify}
                />
              )}
            </div>
          )}
        </>
      )}
    </aside>
  );
}
