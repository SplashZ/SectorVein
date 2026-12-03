import { Handle, Position, type Node, type NodeProps } from '@xyflow/react';
import { Cpu, GitBranch, ShieldCheck } from 'lucide-react';
import type { Credibility, GraphNodeData, RelationTier } from '../../types/graph';

export interface EntityNodeFlowData extends Record<string, unknown> {
  entity: GraphNodeData;
  isSelected: boolean;
  isHighlighted: boolean;
  isDimmed: boolean;
}

const TIER_META: Record<
  RelationTier,
  { label: string; accentBar: string; pillClass: string }
> = {
  CORE: {
    label: '核心锚点',
    accentBar: '#2563EB',
    pillClass: 'bg-blue-500/20 text-blue-200',
  },
  DIRECT: {
    label: '直接',
    accentBar: '#2563EB',
    pillClass: 'bg-blue-50 text-blue-700 border border-blue-200/70',
  },
  INDIRECT: {
    label: '间接',
    accentBar: '#0284C7',
    pillClass: 'bg-sky-50 text-sky-700 border border-sky-200/70',
  },
  EQUITY: {
    label: '参股',
    accentBar: '#D97706',
    pillClass: 'bg-amber-50 text-amber-700 border border-amber-200/70',
  },
};

const CREDIBILITY_DOT: Record<Credibility, { color: string; title: string }> = {
  CONFIRMED: { color: '#059669', title: '实锤（官网/公告/互动易）' },
  HIGH: { color: '#2563EB', title: '高可信（研报/产业库）' },
  UNVERIFIED: { color: '#94A3B8', title: '待验证' },
};

const HIDDEN_HANDLE = '!h-2 !w-2 !border-0 !bg-transparent !opacity-0';

function formatMarketCap(mv: number | null | undefined): string {
  if (mv === null || mv === undefined || Number.isNaN(mv)) return '—';
  return `${Math.round(mv)}亿`;
}

function formatPct(pct: number | null | undefined): { text: string; className: string } {
  if (pct === null || pct === undefined || Number.isNaN(pct)) {
    return { text: '—', className: 'bg-slate-100 text-slate-400' };
  }
  const sign = pct > 0 ? '+' : '';
  const text = `${sign}${pct.toFixed(2)}%`;
  if (pct > 0) return { text, className: 'bg-ashare-upBg text-ashare-up' };
  if (pct < 0) return { text, className: 'bg-ashare-downBg text-ashare-down' };
  return { text: '0.00%', className: 'bg-slate-100 text-slate-600' };
}

export function CoreAnchorNode({ data }: NodeProps<Node<EntityNodeFlowData>>) {
  const { entity, isSelected, isDimmed } = data;
  return (
    <div
      data-entity-card="true"
      data-entity-id={entity.entity_id}
      style={{
        transition: 'opacity 220ms cubic-bezier(0.22, 1, 0.36, 1), transform 180ms ease, box-shadow 180ms ease',
      }}
      className={[
        'relative flex h-[108px] w-[240px] cursor-pointer flex-col justify-between overflow-hidden rounded-[14px] bg-[#0F172A] px-4 py-3.5 text-white',
        isSelected
          ? 'ring-2 ring-blue-500 ring-offset-2 ring-offset-[#F7F8FA] shadow-anchor'
          : 'border border-blue-400/45 shadow-anchor hover:-translate-y-0.5',
        isDimmed ? 'opacity-25' : 'opacity-100',
      ].join(' ')}
    >
      <div className="pointer-events-none absolute -right-8 -top-8 h-24 w-24 rounded-full bg-blue-500/20 blur-2xl" />
      <Handle type="target" position={Position.Left} id="left-in" className={HIDDEN_HANDLE} />
      <Handle type="source" position={Position.Left} id="left-out" className={HIDDEN_HANDLE} />
      <Handle type="source" position={Position.Right} id="right-out" className={HIDDEN_HANDLE} />
      <Handle type="target" position={Position.Right} id="right-in" className={HIDDEN_HANDLE} />
      <Handle type="target" position={Position.Top} id="top-in" className={HIDDEN_HANDLE} />
      <Handle type="source" position={Position.Top} id="top-out" className={HIDDEN_HANDLE} />
      <Handle type="target" position={Position.Bottom} id="bottom-in" className={HIDDEN_HANDLE} />
      <Handle type="source" position={Position.Bottom} id="bottom-out" className={HIDDEN_HANDLE} />

      <div className="flex items-center justify-between">
        <span className="inline-flex items-center gap-1.5 rounded-full bg-blue-500/20 px-2 py-0.5 text-[10px] font-semibold tracking-wide text-blue-200">
          <Cpu className="h-3 w-3" />
          核心锚点 · Ascend
        </span>
        <span className="h-2 w-2 rounded-full bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.9)]" />
      </div>

      <div>
        <div className="text-[17px] font-bold tracking-tight text-white">{entity.name}</div>
        <div className="mt-0.5 truncate text-[11px] text-slate-300">
          AI 算力芯片 · 超节点 · CANN 生态
        </div>
      </div>
    </div>
  );
}

export function StockEntityNode({ data }: NodeProps<Node<EntityNodeFlowData>>) {
  const { entity, isSelected, isHighlighted, isDimmed } = data;
  const tier = TIER_META[entity.relation_tier] ?? TIER_META.DIRECT;
  const cred = CREDIBILITY_DOT[entity.credibility] ?? CREDIBILITY_DOT.HIGH;
  const pct = formatPct(entity.market?.pct_chg);

  return (
    <div
      data-entity-card="true"
      data-entity-id={entity.entity_id}
      style={{
        transition: 'opacity 220ms cubic-bezier(0.22, 1, 0.36, 1), transform 180ms ease, box-shadow 180ms ease, border-color 180ms ease',
      }}
      className={[
        'group relative flex h-[92px] w-[224px] cursor-pointer flex-col justify-between overflow-hidden rounded-[10px] bg-white pl-3.5 pr-3 py-2.5',
        isSelected
          ? 'border border-blue-600 shadow-cardSelected'
          : isHighlighted
            ? 'border border-blue-400/90 shadow-cardHover'
            : 'border border-slate-200/95 shadow-card hover:-translate-y-[1px] hover:border-slate-300 hover:shadow-cardHover',
        isDimmed ? 'opacity-[0.16]' : 'opacity-100',
      ].join(' ')}
    >
      {/* Left 3px semantic tier accent bar */}
      <div
        style={{ backgroundColor: tier.accentBar }}
        className="absolute bottom-1.5 left-0 top-1.5 w-[3px] rounded-r-full"
      />

      <Handle type="target" position={Position.Left} id="left-in" className={HIDDEN_HANDLE} />
      <Handle type="source" position={Position.Left} id="left-out" className={HIDDEN_HANDLE} />
      <Handle type="source" position={Position.Right} id="right-out" className={HIDDEN_HANDLE} />
      <Handle type="target" position={Position.Right} id="right-in" className={HIDDEN_HANDLE} />
      <Handle type="target" position={Position.Top} id="top-in" className={HIDDEN_HANDLE} />
      <Handle type="source" position={Position.Top} id="top-out" className={HIDDEN_HANDLE} />
      <Handle type="target" position={Position.Bottom} id="bottom-in" className={HIDDEN_HANDLE} />
      <Handle type="source" position={Position.Bottom} id="bottom-out" className={HIDDEN_HANDLE} />

      {/* Row 1: Stock Name + 6-digit tabular code */}
      <div className="flex items-baseline justify-between gap-2">
        <span className="truncate text-[14px] font-semibold leading-tight text-ink-primary">
          {entity.name}
        </span>
        <span className="tabular-nums shrink-0 text-[11px] font-medium text-ink-muted">
          {entity.stock_code}
        </span>
      </div>

      {/* Row 2: Sub-segment + tier badge + credibility dot */}
      <div className="flex items-center justify-between gap-1.5">
        <span className="truncate rounded bg-slate-100/90 px-1.5 py-0.5 text-[10px] font-medium text-ink-secondary">
          {entity.sub_segment}
        </span>
        <div className="flex shrink-0 items-center gap-1.5">
          <span className={`rounded-full px-1.5 py-[1px] text-[10px] font-semibold ${tier.pillClass}`}>
            {tier.label}
          </span>
          <span
            title={cred.title}
            style={{ backgroundColor: cred.color }}
            className="h-1.5 w-1.5 rounded-full"
          />
        </div>
      </div>

      {/* Row 3: Compact financial strip (honest fallback when market not yet synced) */}
      <div className="flex items-center justify-between border-t border-slate-100 pt-1.5 text-[11px]">
        {entity.market ? (
          <>
            <span className="tabular-nums font-medium text-ink-secondary">
              市值 {formatMarketCap(entity.market.total_mv)}
            </span>
            <span className={`tabular-nums rounded px-1.5 py-[1px] text-[10px] font-semibold ${pct.className}`}>
              {pct.text}
            </span>
          </>
        ) : (
          <>
            <span className="inline-flex items-center gap-1 text-[10px] text-ink-muted">
              <ShieldCheck className="h-3 w-3 text-emerald-600/80" />
              {entity.products_count} 产品 · {entity.evidences_count} 证据
            </span>
            <span className="tabular-nums rounded bg-slate-50 px-1.5 py-[1px] text-[10px] font-medium text-slate-400">
              待同步行情
            </span>
          </>
        )}
      </div>
    </div>
  );
}

export function RelayEntityNode({ data }: NodeProps<Node<EntityNodeFlowData>>) {
  const { entity, isSelected, isHighlighted, isDimmed } = data;

  return (
    <div
      data-entity-card="true"
      data-entity-id={entity.entity_id}
      style={{
        transition: 'opacity 220ms cubic-bezier(0.22, 1, 0.36, 1), transform 180ms ease, border-color 180ms ease',
      }}
      className={[
        'relative flex h-[68px] w-[204px] cursor-pointer flex-col justify-between rounded-[10px] border-[1.5px] border-dashed bg-[#F1F5F9] px-3 py-2',
        isSelected
          ? 'border-blue-600 bg-blue-50/70 shadow-cardSelected'
          : isHighlighted
            ? 'border-blue-500 bg-white shadow-cardHover'
            : 'border-slate-400/90 hover:-translate-y-[1px] hover:border-slate-500 hover:bg-white',
        isDimmed ? 'opacity-[0.16]' : 'opacity-100',
      ].join(' ')}
    >
      <Handle type="target" position={Position.Left} id="left-in" className={HIDDEN_HANDLE} />
      <Handle type="source" position={Position.Left} id="left-out" className={HIDDEN_HANDLE} />
      <Handle type="source" position={Position.Right} id="right-out" className={HIDDEN_HANDLE} />
      <Handle type="target" position={Position.Right} id="right-in" className={HIDDEN_HANDLE} />
      <Handle type="target" position={Position.Top} id="top-in" className={HIDDEN_HANDLE} />
      <Handle type="source" position={Position.Top} id="top-out" className={HIDDEN_HANDLE} />
      <Handle type="target" position={Position.Bottom} id="bottom-in" className={HIDDEN_HANDLE} />
      <Handle type="source" position={Position.Bottom} id="bottom-out" className={HIDDEN_HANDLE} />

      <div className="flex items-center justify-between gap-2">
        <span className="truncate text-[13px] font-semibold text-ink-primary">{entity.name}</span>
        <span className="inline-flex shrink-0 items-center gap-1 rounded bg-slate-200/80 px-1.5 py-0.5 text-[10px] font-medium text-slate-600">
          <GitBranch className="h-2.5 w-2.5" />
          非上市中继
        </span>
      </div>
      <div className="truncate text-[11px] text-ink-secondary">
        {entity.industry ?? '生态中继实体'} · 领先级整机伙伴
      </div>
    </div>
  );
}
