import { useMemo, useRef, useState } from 'react';
import { Layers, Maximize2, Search, Sparkles, X } from 'lucide-react';
import type { GraphNodeData, QuickFilter, ThemeSummary } from '../../types/graph';

interface TopToolbarProps {
  theme: ThemeSummary;
  nodes: GraphNodeData[];
  filter: QuickFilter;
  onFilterChange: (filter: QuickFilter) => void;
  onSelectNode: (entityId: number) => void;
  onResetView: () => void;
}

const FILTER_OPTIONS: Array<{ value: QuickFilter; label: string }> = [
  { value: 'ALL', label: '全部标的' },
  { value: 'DIRECT_ONLY', label: '仅直接供应' },
  { value: 'A_SHARE_ONLY', label: '仅 A 股' },
];

export function TopToolbar({
  theme,
  nodes,
  filter,
  onFilterChange,
  onSelectNode,
  onResetView,
}: TopToolbarProps) {
  const [query, setQuery] = useState('');
  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const [showLegend, setShowLegend] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const matches = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return [];
    return nodes
      .filter((n) => {
        const hay = `${n.name} ${n.stock_code ?? ''} ${n.sub_segment} ${n.industry ?? ''}`.toLowerCase();
        return hay.includes(q);
      })
      .slice(0, 8);
  }, [nodes, query]);

  const handlePick = (entityId: number) => {
    onSelectNode(entityId);
    setQuery('');
    setIsSearchOpen(false);
    inputRef.current?.blur();
  };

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
            {theme.a_share_count} A股 · {theme.entity_count - theme.a_share_count - 1} 中继
          </span>
        </div>
      </div>

      {/* Center: Search + Quick Filters */}
      <div className="flex items-center gap-3">
        <div className="relative w-72">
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
                handlePick(matches[0].entity_id);
              }
              if (e.key === 'Escape') {
                setQuery('');
                setIsSearchOpen(false);
              }
            }}
            placeholder="搜索代码 / 简称 / 细分环节..."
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

          {isSearchOpen && query.trim().length > 0 && (
            <div className="absolute left-0 right-0 top-10 z-50 overflow-hidden rounded-xl border border-slate-200 bg-white py-1 shadow-lg">
              {matches.length === 0 ? (
                <div className="px-3 py-2 text-[12px] text-slate-400">未找到匹配标的</div>
              ) : (
                matches.map((item) => (
                  <button
                    key={item.entity_id}
                    type="button"
                    onMouseDown={(e) => {
                      e.preventDefault();
                      handlePick(item.entity_id);
                    }}
                    className="flex w-full items-center justify-between px-3 py-2 text-left text-[12px] transition hover:bg-slate-50"
                  >
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-ink-primary">{item.name}</span>
                      <span className="tabular-nums text-[11px] text-ink-muted">
                        {item.stock_code ?? '非上市'}
                      </span>
                    </div>
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-ink-secondary">
                      {item.sub_segment}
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
                  'rounded-md px-2.5 py-1 text-[11px] font-medium transition',
                  active
                    ? 'bg-white text-ink-primary shadow-sm'
                    : 'text-ink-secondary hover:text-ink-primary',
                ].join(' ')}
              >
                {opt.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Right: Legend & Reset View */}
      <div className="flex items-center gap-2">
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
            <div className="absolute right-0 top-10 z-50 w-64 rounded-xl border border-slate-200 bg-white p-3.5 shadow-lg">
              <div className="mb-2 text-[11px] font-semibold text-ink-primary">连线与层级图例</div>
              <div className="space-y-2 text-[11px] text-ink-secondary">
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
                <div className="mt-2 border-t border-slate-100 pt-2 text-[10px] text-slate-400">
                  点击任意标的卡片即高亮其通往华为昇腾的完整穿透链路，并展开投研详情抽屉。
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
