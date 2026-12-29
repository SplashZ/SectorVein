import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  ArrowLeft,
  BarChart3,
  Check,
  ChevronDown,
  Crown,
  Database,
  GitBranch,
  Layers,
  Maximize2,
  MoreHorizontal,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  Upload,
  X,
} from 'lucide-react';
import type {
  FinancialsRefreshMode,
  FullChainRefreshOptions,
  GraphNodeData,
  QuickFilter,
  ThemeSummary,
} from '../../types/graph';
import { formatSyncTimestamp } from '../../utils/financialFormat';
import { searchEntities } from '../../utils/searchMatch';
import { formatTopologyFreshnessLabel, resolveTopologyFreshness } from '../../utils/topologyRefreshHelper';

interface TopToolbarProps {
  theme: ThemeSummary;
  themes: ThemeSummary[];
  nodes: GraphNodeData[];
  filter: QuickFilter;
  isSyncingMarket: boolean;
  isSyncingFinancials: boolean;
  isSyncingFull?: boolean;
  isRefreshingTopology?: boolean;
  onBackToHub: () => void;
  onSwitchTheme: (slug: string) => void;
  onFilterChange: (filter: QuickFilter) => void;
  onSelectNode: (entityId: number) => void;
  onResetView: () => void;
  onOpenAddEntity: () => void;
  onSyncMarket: () => void;
  onSyncFinancials: () => void;
  onConfirmFullChainRefresh?: (options: FullChainRefreshOptions) => void;
  onOpenBulkImport: () => void;
  onOpenComps: () => void;
  onOpenDiagnostics: () => void;
}

const FILTER_OPTIONS: Array<{ value: QuickFilter; label: string; highlight?: boolean }> = [
  { value: 'ALL', label: '全部标的' },
  { value: 'CORE_ONLY', label: '仅看核心', highlight: true },
  { value: 'DIRECT_ONLY', label: '仅直接供应' },
  { value: 'A_SHARE_ONLY', label: '仅 A 股' },
];

export function TopToolbar({
  theme,
  themes,
  nodes,
  filter,
  isSyncingMarket,
  isSyncingFinancials,
  isSyncingFull = false,
  isRefreshingTopology = false,
  onBackToHub,
  onSwitchTheme,
  onFilterChange,
  onSelectNode,
  onResetView,
  onOpenAddEntity,
  onSyncMarket,
  onSyncFinancials,
  onConfirmFullChainRefresh,
  onOpenBulkImport,
  onOpenComps,
  onOpenDiagnostics,
}: TopToolbarProps) {
  const [query, setQuery] = useState('');
  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const [isThemeMenuOpen, setIsThemeMenuOpen] = useState(false);
  const [showLegend, setShowLegend] = useState(false);
  const [showMoreMenu, setShowMoreMenu] = useState(false);
  const [showFullRefreshConfirm, setShowFullRefreshConfirm] = useState(false);
  const [includeMarketOpt, setIncludeMarketOpt] = useState(true);
  const [financialsModeOpt, setFinancialsModeOpt] = useState<FinancialsRefreshMode>('MISSING_ONLY');
  const inputRef = useRef<HTMLInputElement>(null);
  const fullRefreshPopoverRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!showFullRefreshConfirm) return;
    const onDocMouseDown = (e: MouseEvent) => {
      if (fullRefreshPopoverRef.current && !fullRefreshPopoverRef.current.contains(e.target as Node)) {
        setShowFullRefreshConfirm(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setShowFullRefreshConfirm(false);
    };
    document.addEventListener('mousedown', onDocMouseDown);
    window.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onDocMouseDown);
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [showFullRefreshConfirm]);

  const anySyncBusy = isRefreshingTopology || isSyncingFull || isSyncingMarket || isSyncingFinancials;
  const missingFinCount = theme.missing_financials_count ?? 0;

  const matches = useMemo(() => searchEntities(nodes, query, 8), [nodes, query]);
  const relayCount = Math.max(0, theme.entity_count - theme.a_share_count - 1);

  const handlePick = (entityId: number) => {
    onSelectNode(entityId);
    setQuery('');
    setIsSearchOpen(false);
    inputRef.current?.blur();
  };

  const trimmedLen = query.trim().length;

  return (
    <header className="relative z-30 flex h-14 shrink-0 items-center justify-between gap-2.5 border-b border-slate-200/85 bg-white/95 px-4 backdrop-blur-md">
      {/* Left: Back to Hub + Active Theme Switcher */}
      <div className="flex shrink-0 items-center gap-2">
        <button
          type="button"
          data-testid="back-to-hub-btn"
          onClick={onBackToHub}
          title="返回板块工作台"
          className="inline-flex h-8 shrink-0 items-center gap-1 whitespace-nowrap rounded-lg border border-slate-200 bg-slate-50/90 px-2.5 text-[12px] font-medium text-ink-secondary transition hover:border-blue-300 hover:bg-blue-50/50 hover:text-blue-700"
        >
          <ArrowLeft className="h-3.5 w-3.5 shrink-0" />
          <span className="hidden sm:inline">全部板块</span>
        </button>

        <div className="relative shrink-0">
          <button
            type="button"
            data-testid="theme-switcher-btn"
            onClick={() => setIsThemeMenuOpen((v) => !v)}
            onBlur={() => window.setTimeout(() => setIsThemeMenuOpen(false), 180)}
            className="flex h-8 items-center gap-1.5 whitespace-nowrap rounded-lg px-2 transition hover:bg-slate-100/90"
          >
            <div className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-[#0F172A] text-white shadow-xs">
              <Layers className="h-3.5 w-3.5" />
            </div>
            <h1 className="max-w-[140px] truncate text-[14px] font-semibold tracking-tight text-ink-primary xl:max-w-[180px]">
              {theme.name}
            </h1>
            <ChevronDown
              className={`h-3.5 w-3.5 shrink-0 text-slate-400 transition-transform ${isThemeMenuOpen ? 'rotate-180' : ''}`}
            />
          </button>

          {isThemeMenuOpen && (
            <div
              data-testid="theme-switcher-menu"
              className="editorial-scroll absolute left-0 top-10 z-50 max-h-[360px] w-80 overflow-y-auto rounded-xl border border-slate-200 bg-white py-1.5 shadow-xl"
            >
              <div className="px-3 py-1 text-[11px] font-medium text-ink-muted">
                切换已生成板块（{themes.length}）
              </div>
              {themes.map((item) => {
                const isActive = item.slug === theme.slug;
                const itemFreshness = resolveTopologyFreshness(item);
                return (
                  <button
                    key={item.slug}
                    type="button"
                    onMouseDown={(e) => {
                      e.preventDefault();
                      setIsThemeMenuOpen(false);
                      if (!isActive) onSwitchTheme(item.slug);
                    }}
                    className={[
                      'flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-[12.5px] transition',
                      isActive ? 'bg-blue-50/70 font-semibold text-blue-800' : 'text-ink-primary hover:bg-slate-50',
                    ].join(' ')}
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <span className="truncate">{item.name}</span>
                        <span
                          className={`shrink-0 rounded-full px-1.5 py-[1px] text-[10px] font-medium ${
                            item.source_type === 'CURATED'
                              ? 'bg-blue-50 text-blue-700'
                              : 'bg-teal-50 text-teal-700'
                          }`}
                        >
                          {item.source_type === 'CURATED' ? '精校' : '自动'}
                        </span>
                      </div>
                      <div
                        className={`tabular-nums mt-0.5 text-[10.5px] font-normal ${
                          itemFreshness.isVerifiedLatest ? 'text-emerald-700' : 'text-ink-muted'
                        }`}
                      >
                        {itemFreshness.cardLabel} {itemFreshness.timeText}
                      </div>
                    </div>
                    <div className="flex shrink-0 items-center gap-1.5 text-[11px] text-ink-muted">
                      <span className="tabular-nums">{item.a_share_count} 股</span>
                      {isActive && <Check className="h-3.5 w-3.5 text-blue-600" />}
                    </div>
                  </button>
                );
              })}
              <div className="mt-1 border-t border-slate-100 pt-1">
                <button
                  type="button"
                  onMouseDown={(e) => {
                    e.preventDefault();
                    setIsThemeMenuOpen(false);
                    onBackToHub();
                  }}
                  className="flex w-full items-center gap-1.5 px-3 py-2 text-[12px] font-medium text-blue-700 hover:bg-blue-50/60"
                >
                  <Plus className="h-3.5 w-3.5" />
                  探索或新建其他板块
                </button>
              </div>
            </div>
          )}
        </div>

        <span className="tabular-nums hidden shrink-0 whitespace-nowrap rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-ink-secondary xl:inline">
          {theme.a_share_count} A股{relayCount > 0 ? ` · ${relayCount} 中继` : ''}
        </span>
      </div>

      {/* Center: Pinyin + Code/Name/Segment Search & Quick Filters */}
      <div className="flex min-w-0 items-center gap-2">
        <div className="relative w-48 xl:w-64">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onFocus={() => setIsSearchOpen(true)}
            onBlur={() => setTimeout(() => setIsSearchOpen(false), 160)}
            onChange={(e) => {
              setQuery(e.target.value);
              setIsSearchOpen(true);
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && matches.length > 0) {
                handlePick(matches[0].node.entity_id);
              }
              if (e.key === 'Escape') {
                setQuery('');
                setIsSearchOpen(false);
              }
            }}
            placeholder="搜索代码 / 简称 / 拼音 / 赛道"
            className="h-8 w-full rounded-lg border border-slate-200 bg-slate-50/80 pl-8 pr-7 text-[12px] text-ink-primary placeholder:text-slate-400 transition focus:border-blue-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-500/15"
          />
          {query && (
            <button
              type="button"
              onClick={() => setQuery('')}
              aria-label="清空搜索"
              className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}

          {isSearchOpen && trimmedLen > 0 && (
            <div
              data-testid="search-dropdown"
              className="editorial-scroll absolute left-0 top-10 z-50 max-h-[420px] w-[420px] max-w-[calc(100vw-32px)] overflow-y-auto rounded-xl border border-slate-200 bg-white py-1.5 shadow-xl"
            >
              {matches.length === 0 ? (
                <div className="px-3.5 py-2.5 text-[12px] text-slate-400">未找到匹配标的</div>
              ) : (
                matches.map(({ node, pinyinInitials, matchedByPinyin }) => {
                  const pct = node.market?.pct_chg;
                  const pctClass =
                    pct === null || pct === undefined
                      ? 'text-slate-400'
                      : pct > 0
                        ? 'text-ashare-up'
                        : pct < 0
                          ? 'text-ashare-down'
                          : 'text-slate-500';
                  return (
                    <button
                      key={node.entity_id}
                      type="button"
                      onMouseDown={(e) => {
                        e.preventDefault();
                        handlePick(node.entity_id);
                      }}
                      className="flex w-full flex-col gap-1 border-b border-slate-100/80 px-3.5 py-2.5 text-left transition last:border-b-0 hover:bg-slate-50/90"
                    >
                      <div className="flex items-center justify-between gap-3">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="whitespace-nowrap text-[13px] font-semibold text-ink-primary">
                            {node.name}
                          </span>
                          {node.status_tier === 'CORE_LEADER' && node.entity_type === 'A_SHARE' && (
                            <span className="inline-flex shrink-0 items-center gap-0.5 whitespace-nowrap rounded-full border border-amber-200 bg-amber-50 px-1.5 py-[1px] text-[12px] font-semibold leading-none text-amber-800">
                              <Crown className="h-3 w-3 text-amber-500" />
                              核心
                            </span>
                          )}
                          <span className="tabular-nums shrink-0 whitespace-nowrap text-[12px] font-medium text-ink-muted">
                            {node.stock_code ?? '非上市中继'}
                          </span>
                          {matchedByPinyin && (
                            <span className="tabular-nums shrink-0 whitespace-nowrap rounded bg-blue-50 px-1.5 py-0.5 text-[12px] font-semibold leading-none tracking-wider text-blue-700">
                              <span className="underline decoration-blue-400">
                                {pinyinInitials.slice(0, trimmedLen)}
                              </span>
                              <span className="text-blue-400">{pinyinInitials.slice(trimmedLen)}</span>
                            </span>
                          )}
                        </div>
                        <span className="shrink-0 whitespace-nowrap rounded-md bg-slate-100 px-2 py-0.5 text-[12px] font-medium text-ink-secondary">
                          {node.sub_segment}
                        </span>
                      </div>

                      <div className="flex items-center justify-between gap-2 text-[12px] text-ink-muted">
                        <span className="whitespace-nowrap">
                          {node.layer_code === 'upstream'
                            ? '上游'
                            : node.layer_code === 'downstream'
                              ? '下游'
                              : '中游'}
                          {' · '}
                          {node.relation_tier === 'DIRECT'
                            ? '直接供应'
                            : node.relation_tier === 'INDIRECT'
                              ? '二级间接'
                              : node.relation_tier === 'EQUITY'
                                ? '股权参股'
                                : '核心锚点'}
                        </span>
                        {node.market && (
                          <span className="tabular-nums flex items-center gap-2 whitespace-nowrap">
                            <span>
                              市值 {node.market.total_mv !== null ? `${Math.round(node.market.total_mv)}亿` : '—'}
                            </span>
                            <span className={`font-semibold ${pctClass}`}>
                              {pct !== null && pct !== undefined
                                ? `${pct > 0 ? '+' : ''}${pct.toFixed(2)}%`
                                : '—'}
                            </span>
                          </span>
                        )}
                      </div>
                    </button>
                  );
                })
              )}
            </div>
          )}
        </div>

        {/* Quick filter segmented control */}
        <div className="flex shrink-0 items-center rounded-lg border border-slate-200/90 bg-slate-100/75 p-0.5">
          {FILTER_OPTIONS.map((opt) => {
            const active = filter === opt.value;
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() => onFilterChange(opt.value)}
                className={[
                  'inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-md px-2 py-1 text-[11px] font-medium transition',
                  active
                    ? 'bg-white text-ink-primary shadow-sm'
                    : 'text-ink-secondary hover:text-ink-primary',
                ].join(' ')}
              >
                {opt.highlight && <Crown className="h-3 w-3 shrink-0 text-amber-500" />}
                {opt.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Right: Quick Add, Sync Controls, Legend & Reset View */}
      <div className="flex items-center gap-1.5">
        <button
          type="button"
          data-testid="open-add-entity-btn"
          onClick={onOpenAddEntity}
          className="inline-flex h-8 shrink-0 items-center gap-1 whitespace-nowrap rounded-lg bg-[#0F172A] px-2.5 text-[12px] font-medium text-white shadow-xs transition hover:bg-slate-800"
        >
          <Plus className="h-3.5 w-3.5" />
          新增标的
        </button>

        {/* Standalone Full-Chain Refresh Button + 2-Step Anti-Misoperation Popover */}
        <div ref={fullRefreshPopoverRef} className="relative shrink-0">
          <button
            type="button"
            data-testid="full-chain-refresh-btn"
            disabled={anySyncBusy}
            onClick={() => setShowFullRefreshConfirm((v) => !v)}
            title="一站式更新当前板块：产业链拓扑增量比对 + 最新行情 + 定期财报（需二次确认）"
            className={[
              'inline-flex h-8 items-center gap-1 whitespace-nowrap rounded-lg border px-2.5 text-[12px] font-semibold transition disabled:cursor-not-allowed disabled:opacity-60',
              showFullRefreshConfirm
                ? 'border-indigo-300 bg-indigo-100/85 text-indigo-800 shadow-2xs'
                : 'border-indigo-200/95 bg-indigo-50/70 text-indigo-700 hover:border-indigo-300 hover:bg-indigo-100/60',
            ].join(' ')}
          >
            <GitBranch
              className={`h-3.5 w-3.5 shrink-0 text-indigo-600 ${
                isRefreshingTopology || isSyncingFull ? 'animate-spin' : ''
              }`}
            />
            {isRefreshingTopology ? '比对拓扑...' : isSyncingFull ? '全链同步中' : '全链更新'}
          </button>

          {showFullRefreshConfirm && (
            <div
              data-testid="full-refresh-popover"
              className="absolute right-0 top-10 z-50 w-[348px] rounded-xl border border-slate-200 bg-white p-4 shadow-xl"
            >
              <div className="flex items-center justify-between gap-2">
                <div className="inline-flex items-center gap-1.5 text-[13px] font-bold text-ink-primary">
                  <ShieldCheck className="h-4 w-4 text-indigo-600" />
                  「{theme.name}」全链更新
                </div>
                <button
                  type="button"
                  onClick={() => setShowFullRefreshConfirm(false)}
                  aria-label="关闭确认框"
                  className="rounded p-0.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>

              {/* Per-theme authentic 3-track timestamps */}
              <div className="mt-2.5 space-y-1.5 rounded-lg border border-slate-100 bg-slate-50/90 px-3 py-2 text-[11px]">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-ink-muted">拓扑结构</span>
                  {theme.last_topology_check_at ? (
                    <span className="inline-flex items-center gap-1.5">
                      <span className="rounded-full bg-emerald-50 px-1.5 py-[1px] text-[10px] font-semibold text-emerald-700">
                        已是最新
                      </span>
                      <span className="tabular-nums font-semibold text-emerald-800">
                        {formatSyncTimestamp(theme.last_topology_check_at)}
                      </span>
                    </span>
                  ) : (
                    <span className="tabular-nums font-medium text-ink-secondary">
                      变更于 {formatTopologyFreshnessLabel(theme)}
                    </span>
                  )}
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-ink-muted">本板块行情</span>
                  <span className="tabular-nums font-medium text-ink-secondary">
                    {theme.last_market_sync_at
                      ? formatSyncTimestamp(theme.last_market_sync_at)
                      : '待同步实盘'}
                  </span>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-ink-muted">本板块财报</span>
                  <span className="tabular-nums font-medium text-ink-secondary">
                    {theme.last_financial_sync_at
                      ? formatSyncTimestamp(theme.last_financial_sync_at)
                      : '尚未同步'}
                    {missingFinCount > 0 ? `（缺 ${missingFinCount} 家）` : ''}
                  </span>
                </div>
              </div>

              {/* 3-Step Pipeline Configuration */}
              <div className="mt-3 space-y-2 text-[11.5px]">
                <div className="flex items-start gap-2 rounded-lg border border-indigo-100 bg-indigo-50/45 px-2.5 py-2 text-ink-primary">
                  <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-indigo-600" />
                  <div>
                    <div className="font-semibold">1. 产业链拓扑增量比对</div>
                    <div className="mt-0.5 text-[10.5px] leading-snug text-ink-secondary">
                      有结构差异时弹窗审阅（保护人工锁与论点），无差异自动直通下一步
                    </div>
                  </div>
                </div>

                <label className="flex cursor-pointer items-center justify-between rounded-lg border border-slate-200/85 bg-white px-2.5 py-2 transition hover:border-slate-300">
                  <span className="flex items-center gap-2 font-medium text-ink-primary">
                    <input
                      type="checkbox"
                      data-testid="full-opt-market-checkbox"
                      checked={includeMarketOpt}
                      onChange={(e) => setIncludeMarketOpt(e.target.checked)}
                      className="h-3.5 w-3.5 rounded border-slate-300 text-indigo-600"
                    />
                    2. 同步本板块实时行情与估值
                  </span>
                  <span className="text-[10.5px] text-ink-muted">约 3–5 秒</span>
                </label>

                <div className="rounded-lg border border-slate-200/85 bg-white px-2.5 py-2">
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-ink-primary">3. 定期财报同步策略</span>
                    <span className="text-[10.5px] text-ink-muted">保护人工锁财报</span>
                  </div>
                  <div className="mt-1.5 grid grid-cols-3 gap-1 rounded-lg bg-slate-100/85 p-0.5 text-[11px]">
                    <button
                      type="button"
                      data-testid="full-opt-fin-missing"
                      onClick={() => setFinancialsModeOpt('MISSING_ONLY')}
                      className={[
                        'rounded-md px-1.5 py-1 font-medium transition',
                        financialsModeOpt === 'MISSING_ONLY'
                          ? 'bg-white font-semibold text-indigo-700 shadow-2xs'
                          : 'text-ink-secondary hover:text-ink-primary',
                      ].join(' ')}
                    >
                      补齐缺失{missingFinCount > 0 ? `(${missingFinCount})` : ''}
                    </button>
                    <button
                      type="button"
                      data-testid="full-opt-fin-all"
                      onClick={() => setFinancialsModeOpt('ALL')}
                      className={[
                        'rounded-md px-1.5 py-1 font-medium transition',
                        financialsModeOpt === 'ALL'
                          ? 'bg-white font-semibold text-indigo-700 shadow-2xs'
                          : 'text-ink-secondary hover:text-ink-primary',
                      ].join(' ')}
                    >
                      全链重刷
                    </button>
                    <button
                      type="button"
                      data-testid="full-opt-fin-skip"
                      onClick={() => setFinancialsModeOpt('SKIP')}
                      className={[
                        'rounded-md px-1.5 py-1 font-medium transition',
                        financialsModeOpt === 'SKIP'
                          ? 'bg-white font-semibold text-slate-700 shadow-2xs'
                          : 'text-ink-secondary hover:text-ink-primary',
                      ].join(' ')}
                    >
                      本次跳过
                    </button>
                  </div>
                </div>
              </div>

              <div className="mt-3.5 flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowFullRefreshConfirm(false)}
                  className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-[11.5px] font-medium text-ink-secondary transition hover:bg-slate-50"
                >
                  取消
                </button>
                <button
                  type="button"
                  data-testid="confirm-full-refresh-btn"
                  disabled={anySyncBusy}
                  onClick={() => {
                    setShowFullRefreshConfirm(false);
                    onConfirmFullChainRefresh?.({
                      includeMarket: includeMarketOpt,
                      financialsMode: financialsModeOpt,
                    });
                  }}
                  className="inline-flex items-center gap-1 rounded-lg bg-[#0F172A] px-3.5 py-1.5 text-[11.5px] font-semibold text-white shadow-xs transition hover:bg-slate-800 disabled:opacity-60"
                >
                  <GitBranch className="h-3 w-3" />
                  开始全链更新
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Lightweight Quick Single-Dimension Refresh Capsule (Market | Financials only) */}
        <div className="flex shrink-0 items-center rounded-lg border border-slate-200 bg-white p-0.5">
          <button
            type="button"
            data-testid="sync-market-btn"
            disabled={isSyncingMarket || isSyncingFull}
            onClick={onSyncMarket}
            title="仅快速同步本板块 A 股最新行情与估值"
            className="inline-flex h-7 items-center gap-1 whitespace-nowrap rounded-md px-2 text-[11px] font-medium text-ink-secondary transition hover:bg-slate-50 hover:text-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <RefreshCw className={`h-3 w-3 text-blue-600 ${isSyncingMarket ? 'animate-spin' : ''}`} />
            {isSyncingMarket ? '同步中' : '行情'}
          </button>
          <span className="h-3.5 w-px bg-slate-200" />
          <button
            type="button"
            data-testid="sync-financials-btn"
            disabled={isSyncingFinancials || isSyncingFull}
            onClick={onSyncFinancials}
            title="仅同步本板块 A 股近 4 季度及近 3 年度财报（保护人工锁定记录）"
            className="inline-flex h-7 items-center gap-1 whitespace-nowrap rounded-md px-2 text-[11px] font-medium text-ink-secondary transition hover:bg-slate-50 hover:text-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Database className={`h-3 w-3 text-emerald-600 ${isSyncingFinancials ? 'animate-pulse' : ''}`} />
            {isSyncingFinancials ? '同步中' : '财报'}
          </button>
        </div>

        <div className="relative shrink-0">
          <button
            type="button"
            title="地位分级与连线图例"
            aria-label="地位分级与连线图例"
            onClick={() => setShowLegend((v) => !v)}
            className="inline-flex h-8 shrink-0 items-center gap-1 whitespace-nowrap rounded-lg border border-slate-200 bg-white px-2.5 text-[12px] font-medium text-ink-secondary transition hover:border-slate-300 hover:text-ink-primary"
          >
            <Sparkles className="h-3.5 w-3.5 shrink-0 text-blue-600" />
            <span className="hidden min-[1400px]:inline">图例</span>
          </button>
          {showLegend && (
            <div className="absolute right-0 top-10 z-50 w-72 rounded-xl border border-slate-200 bg-white p-3.5 shadow-lg">
              <div className="mb-2 text-[11px] font-semibold text-ink-primary">地位分级与连线图例</div>
              <div className="space-y-2 text-[11px] text-ink-secondary">
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-1.5">
                    <Crown className="h-3 w-3 text-amber-500" />
                    核心龙头（蓝金眉线 · 置顶）
                  </span>
                  <span className="text-[10px] text-blue-600">●●●</span>
                </div>
                <div className="flex items-center justify-between">
                  <span>骨干主力（纯白标准卡）</span>
                  <span className="text-[10px] text-sky-500">●●○</span>
                </div>
                <div className="flex items-center justify-between">
                  <span>弹性关联（浅灰紧凑卡）</span>
                  <span className="text-[10px] text-amber-500">●○○</span>
                </div>
                <div className="my-2 border-t border-slate-100" />
                <div className="flex items-center gap-2">
                  <span className="h-0.5 w-6 bg-[#2563EB]" />
                  <span>实线流光：直接供应 / 核心伙伴</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="h-0.5 w-6 border-t-2 border-dashed border-[#0284C7]" />
                  <span>虚线：二级间接供应</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="h-0.5 w-6 border-t-2 border-dotted border-[#D97706]" />
                  <span>点划线：股权参股 / 资本关联</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="h-0.5 w-6 bg-[#0D9488]" />
                  <span>青绿实线：下游软件 / 算力生态</span>
                </div>
              </div>
            </div>
          )}
        </div>

        <button
          type="button"
          title="适应画布"
          aria-label="适应画布"
          onClick={onResetView}
          className="inline-flex h-8 shrink-0 items-center gap-1 whitespace-nowrap rounded-lg border border-slate-200 bg-white px-2.5 text-[12px] font-medium text-ink-secondary transition hover:border-slate-300 hover:text-ink-primary"
        >
          <Maximize2 className="h-3.5 w-3.5 shrink-0" />
          <span className="hidden min-[1400px]:inline">适应画布</span>
        </button>

        <div className="relative shrink-0">
          <button
            type="button"
            data-testid="more-tools-btn"
            onClick={() => setShowMoreMenu((v) => !v)}
            onBlur={() => window.setTimeout(() => setShowMoreMenu(false), 180)}
            title="更多工具"
            aria-label="更多工具"
            className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-slate-200 bg-white text-ink-secondary transition hover:border-slate-300 hover:text-ink-primary"
          >
            <MoreHorizontal className="h-4 w-4" />
          </button>
          {showMoreMenu && (
            <div
              data-testid="more-tools-menu"
              className="absolute right-0 top-10 z-50 w-48 rounded-xl border border-slate-200 bg-white py-1.5 shadow-xl"
            >
              <button
                type="button"
                data-testid="open-comps-btn"
                onMouseDown={(e) => {
                  e.preventDefault();
                  setShowMoreMenu(false);
                  onOpenComps();
                }}
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-[12px] font-medium text-ink-primary transition hover:bg-slate-50"
              >
                <BarChart3 className="h-3.5 w-3.5 text-indigo-600" />
                同环节横向对比
              </button>
              <button
                type="button"
                data-testid="open-bulk-import-btn"
                onMouseDown={(e) => {
                  e.preventDefault();
                  setShowMoreMenu(false);
                  onOpenBulkImport();
                }}
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-[12px] font-medium text-ink-primary transition hover:bg-slate-50"
              >
                <Upload className="h-3.5 w-3.5 text-emerald-600" />
                批量导入标的
              </button>
              <button
                type="button"
                data-testid="open-diagnostics-btn"
                onMouseDown={(e) => {
                  e.preventDefault();
                  setShowMoreMenu(false);
                  onOpenDiagnostics();
                }}
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-[12px] font-medium text-ink-primary transition hover:bg-slate-50"
              >
                <Activity className="h-3.5 w-3.5 text-blue-600" />
                系统健康与源诊断
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
