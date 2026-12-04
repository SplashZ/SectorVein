import { useMemo, useRef, useState } from 'react';
import { Crown, Database, Layers, Maximize2, RefreshCw, Search, Sparkles, X } from 'lucide-react';
import type { GraphNodeData, QuickFilter, ThemeSummary } from '../../types/graph';
import { searchEntities } from '../../utils/searchMatch';

interface TopToolbarProps {
  theme: ThemeSummary;
  nodes: GraphNodeData[];
  filter: QuickFilter;
  isSyncingMarket: boolean;
  isSyncingFinancials: boolean;
  onFilterChange: (filter: QuickFilter) => void;
  onSelectNode: (entityId: number) => void;
  onResetView: () => void;
  onSyncMarket: () => void;
  onSyncFinancials: () => void;
}

const FILTER_OPTIONS: Array<{ value: QuickFilter; label: string; highlight?: boolean }> = [
  { value: 'ALL', label: '全部标的' },
  { value: 'CORE_ONLY', label: '仅看核心', highlight: true },
  { value: 'DIRECT_ONLY', label: '仅直接供应' },
  { value: 'A_SHARE_ONLY', label: '仅 A 股' },
];

export function TopToolbar({
  theme,
  nodes,
  filter,
  isSyncingMarket,
  isSyncingFinancials,
  onFilterChange,
  onSelectNode,
  onResetView,
  onSyncMarket,
  onSyncFinancials,
}: TopToolbarProps) {
  const [query, setQuery] = useState('');
  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const [showLegend, setShowLegend] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const matches = useMemo(() => searchEntities(nodes, query, 8), [nodes, query]);

  const handlePick = (entityId: number) => {
    onSelectNode(entityId);
    setQuery('');
    setIsSearchOpen(false);
    inputRef.current?.blur();
  };

  const trimmedLen = query.trim().length;

  return (
    <header className="relative z-30 flex h-14 shrink-0 items-center justify-between gap-4 border-b border-slate-200/85 bg-white/95 px-5 backdrop-blur-md">
      {/* Left: Brand & Active Theme */}
      <div className="flex items-center gap-3">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#0F172A] text-white shadow-sm">
          <Layers className="h-4 w-4" />
        </div>
        <div className="flex items-center gap-2.5">
          <h1 className="text-[15px] font-semibold tracking-tight text-ink-primary">
            {theme.name}
          </h1>
          <span className="tabular-nums rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-ink-secondary">
            {theme.a_share_count} A股 · {Math.max(0, theme.entity_count - theme.a_share_count - 1)} 中继
          </span>
        </div>
      </div>

      {/* Center: Pinyin + Code/Name/Segment Search & Quick Filters */}
      <div className="flex items-center gap-2.5">
        <div className="relative w-60 xl:w-64">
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
            placeholder="搜索代码 / 简称 / 拼音首字母 / 赛道..."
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
              className="absolute left-0 right-0 top-10 z-50 overflow-hidden rounded-xl border border-slate-200 bg-white py-1 shadow-lg"
            >
              {matches.length === 0 ? (
                <div className="px-3 py-2 text-[12px] text-slate-400">未找到匹配标的</div>
              ) : (
                matches.map(({ node, pinyinInitials, matchedByPinyin }) => (
                  <button
                    key={node.entity_id}
                    type="button"
                    onMouseDown={(e) => {
                      e.preventDefault();
                      handlePick(node.entity_id);
                    }}
                    className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-[12px] transition hover:bg-slate-50"
                  >
                    <div className="flex min-w-0 items-center gap-1.5">
                      <span className="truncate font-semibold text-ink-primary">{node.name}</span>
                      {node.status_tier === 'CORE_LEADER' && node.entity_type === 'A_SHARE' && (
                        <Crown className="h-3 w-3 shrink-0 text-amber-500" />
                      )}
                      <span className="tabular-nums shrink-0 text-[11px] text-ink-muted">
                        {node.stock_code ?? '非上市'}
                      </span>
                      {matchedByPinyin && (
                        <span className="tabular-nums rounded bg-blue-50 px-1 py-0.5 text-[10px] font-semibold tracking-wider text-blue-700">
                          <span className="underline decoration-blue-400">
                            {pinyinInitials.slice(0, trimmedLen)}
                          </span>
                          <span className="text-blue-400">{pinyinInitials.slice(trimmedLen)}</span>
                        </span>
                      )}
                    </div>
                    <span className="shrink-0 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-ink-secondary">
                      {node.sub_segment}
                    </span>
                  </button>
                ))
              )}
            </div>
          )}
        </div>

        {/* Quick filter segmented control */}
        <div className="flex items-center rounded-lg border border-slate-200/90 bg-slate-100/75 p-0.5">
          {FILTER_OPTIONS.map((opt) => {
            const active = filter === opt.value;
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() => onFilterChange(opt.value)}
                className={[
                  'inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-[11px] font-medium transition',
                  active
                    ? 'bg-white text-ink-primary shadow-sm'
                    : 'text-ink-secondary hover:text-ink-primary',
                ].join(' ')}
              >
                {opt.highlight && <Crown className="h-3 w-3 text-amber-500" />}
                {opt.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Right: Sync Controls, Legend & Reset View */}
      <div className="flex items-center gap-2">
        <div className="flex items-center rounded-lg border border-slate-200 bg-white p-0.5">
          <button
            type="button"
            data-testid="sync-market-btn"
            disabled={isSyncingMarket}
            onClick={onSyncMarket}
            title="同步全链 A 股最新行情与估值（支持多源自动降级）"
            className="inline-flex h-7 items-center gap-1.5 rounded-md px-2 text-[11px] font-medium text-ink-secondary transition hover:bg-slate-50 hover:text-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <RefreshCw className={`h-3 w-3 text-blue-600 ${isSyncingMarket ? 'animate-spin' : ''}`} />
            {isSyncingMarket ? '行情同步中' : '同步行情'}
          </button>
          <span className="h-3.5 w-px bg-slate-200" />
          <button
            type="button"
            data-testid="sync-financials-btn"
            disabled={isSyncingFinancials}
            onClick={onSyncFinancials}
            title="同步全链 A 股近 4 季度及近 3 年度财报（保护人工锁定记录）"
            className="inline-flex h-7 items-center gap-1.5 rounded-md px-2 text-[11px] font-medium text-ink-secondary transition hover:bg-slate-50 hover:text-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Database className={`h-3 w-3 text-emerald-600 ${isSyncingFinancials ? 'animate-pulse' : ''}`} />
            {isSyncingFinancials ? '财报同步中' : '同步财报'}
          </button>
        </div>

        <div className="relative">
          <button
            type="button"
            onClick={() => setShowLegend((v) => !v)}
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 text-[12px] font-medium text-ink-secondary transition hover:border-slate-300 hover:text-ink-primary"
          >
            <Sparkles className="h-3.5 w-3.5 text-blue-600" />
            图例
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
          onClick={onResetView}
          className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 text-[12px] font-medium text-ink-secondary transition hover:border-slate-300 hover:text-ink-primary"
        >
          <Maximize2 className="h-3.5 w-3.5" />
          适应画布
        </button>
      </div>
    </header>
  );
}
