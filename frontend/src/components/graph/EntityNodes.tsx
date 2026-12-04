import { Handle, Position, type Node, type NodeProps } from '@xyflow/react';
import { Cpu, Crown, GitBranch, ShieldCheck } from 'lucide-react';
import type { Credibility, GraphNodeData, RelationTier, StatusTier } from '../../types/graph';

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

function BindingDots({ status }: { status: StatusTier }) {
  const filled = status === 'CORE_LEADER' ? 3 : status === 'KEY_PLAYER' ? 2 : 1;
  const activeColor =
    status === 'CORE_LEADER' ? 'bg-blue-600' : status === 'KEY_PLAYER' ? 'bg-sky-500' : 'bg-amber-500';
  const title =
    status === 'CORE_LEADER'
      ? '核心龙头（高绑定深度）'
      : status === 'KEY_PLAYER'
        ? '骨干主力（中绑定深度）'
        : '弹性关联（间接/参股）';

  return (
    <span title={title} className="inline-flex items-center gap-[3px]">
      {[0, 1, 2].map((idx) => (
        <span
          key={idx}
          className={`h-[5px] w-[5px] rounded-full ${idx < filled ? activeColor : 'bg-slate-200'}`}
        />
      ))}
    </span>
  );
}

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

function AllHandles() {
  return (
    <>
      <Handle type="target" position={Position.Left} id="left-in" className={HIDDEN_HANDLE} />
      <Handle type="source" position={Position.Left} id="left-out" className={HIDDEN_HANDLE} />
      <Handle type="source" position={Position.Right} id="right-out" className={HIDDEN_HANDLE} />
      <Handle type="target" position={Position.Right} id="right-in" className={HIDDEN_HANDLE} />
      <Handle type="target" position={Position.Top} id="top-in" className={HIDDEN_HANDLE} />
      <Handle type="source" position={Position.Top} id="top-out" className={HIDDEN_HANDLE} />
      <Handle type="target" position={Position.Bottom} id="bottom-in" className={HIDDEN_HANDLE} />
      <Handle type="source" position={Position.Bottom} id="bottom-out" className={HIDDEN_HANDLE} />
    </>
  );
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
        'relative flex h-[108px] w-[236px] cursor-pointer flex-col justify-between overflow-hidden rounded-[14px] bg-[#0F172A] px-4 py-3.5 text-white',
        isSelected
          ? 'ring-2 ring-blue-500 ring-offset-2 ring-offset-[#F7F8FA] shadow-anchor'
          : 'border border-blue-400/45 shadow-anchor hover:-translate-y-0.5',
        isDimmed ? 'opacity-25' : 'opacity-100',
      ].join(' ')}
    >
      <div className="pointer-events-none absolute -right-8 -top-8 h-24 w-24 rounded-full bg-blue-500/20 blur-2xl" />
      <AllHandles />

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

  const isLeader = entity.status_tier === 'CORE_LEADER';
  const isElastic = entity.status_tier === 'ELASTIC';

  const heightClass = isLeader ? 'h-[96px]' : isElastic ? 'h-[78px]' : 'h-[88px]';
  const surfaceClass = isLeader
    ? 'bg-gradient-to-b from-white to-[#F8FAFF]'
    : isElastic
      ? 'bg-[#FAFBFC]'
      : 'bg-white';

  const borderShadowClass = isSelected
    ? 'border border-blue-600 shadow-cardSelected'
    : isHighlighted
      ? 'border border-blue-400/90 shadow-cardHover'
      : isLeader
        ? 'border border-blue-200/95 shadow-[0_4px_14px_rgba(37,99,235,0.08)] hover:-translate-y-[1px] hover:border-blue-300 hover:shadow-cardHover'
        : isElastic
          ? 'border border-slate-200/80 shadow-xs hover:-translate-y-[1px] hover:border-slate-300 hover:bg-white'
          : 'border border-slate-200/95 shadow-card hover:-translate-y-[1px] hover:border-slate-300 hover:shadow-cardHover';

  return (
    <div
      data-entity-card="true"
      data-entity-id={entity.entity_id}
      data-status-tier={entity.status_tier}
      style={{
        transition: 'opacity 220ms cubic-bezier(0.22, 1, 0.36, 1), transform 180ms ease, box-shadow 180ms ease, border-color 180ms ease',
      }}
      className={[
        'group relative flex w-[214px] cursor-pointer flex-col justify-between overflow-hidden rounded-[10px] pl-3.5 pr-3',
        isLeader ? 'pb-2 pt-2.5' : isElastic ? 'py-2' : 'py-2.5',
        heightClass,
        surfaceClass,
        borderShadowClass,
        isDimmed ? 'opacity-[0.16]' : 'opacity-100',
      ].join(' ')}
    >
      {/* Top 2.5px crown gradient accent line for CORE_LEADER */}
      {isLeader && (
        <div className="pointer-events-none absolute left-0 right-0 top-0 h-[2.5px] bg-gradient-to-r from-blue-600 via-indigo-500 to-amber-400" />
      )}

      {/* Left 3px semantic tier accent bar */}
      <div
        style={{ backgroundColor: tier.accentBar }}
        className={`absolute bottom-1.5 left-0 ${isLeader ? 'top-2' : 'top-1.5'} w-[3px] rounded-r-full`}
      />

      <AllHandles />

      {/* Row 1: Stock Name + Core badge + 6-digit tabular code */}
      <div className="flex items-center justify-between gap-1.5">
        <div className="flex min-w-0 items-center gap-1.5">
          <span
            className={`truncate leading-tight text-ink-primary ${
              isLeader ? 'text-[14px] font-bold' : isElastic ? 'text-[13px] font-semibold' : 'text-[14px] font-semibold'
            }`}
          >
            {entity.name}
          </span>
          {isLeader && (
            <span className="inline-flex shrink-0 items-center gap-0.5 rounded-full border border-amber-200/90 bg-amber-50 px-1.5 py-[1px] text-[9px] font-semibold text-amber-800">
              <Crown className="h-2.5 w-2.5 text-amber-500" />
              核心
            </span>
          )}
        </div>
        <span className="tabular-nums shrink-0 text-[11px] font-medium text-ink-muted">
          {entity.stock_code}
        </span>
      </div>

      {/* Row 2: Binding dots + relation tier pill + credibility dot */}
      <div className="flex items-center justify-between gap-1.5">
        <div className="flex items-center gap-1.5">
          <BindingDots status={entity.status_tier} />
          <span className="text-[10px] font-medium text-ink-muted">
            {isLeader ? '核心龙头' : isElastic ? '弹性关联' : '骨干主力'}
          </span>
        </div>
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

      {/* Row 3: Compact financial/evidence strip */}
      <div className="flex items-center justify-between border-t border-slate-100 pt-1 text-[10px]">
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
            <span className="inline-flex items-center gap-1 text-ink-muted">
              <ShieldCheck className="h-3 w-3 text-emerald-600/80" />
              {entity.products_count} 产品 · {entity.evidences_count} 证据
            </span>
            <span className="tabular-nums rounded bg-slate-100/80 px-1.5 py-[1px] font-medium text-slate-400">
              待同步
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
        'relative flex h-[70px] w-[214px] cursor-pointer flex-col justify-between rounded-[10px] border-[1.5px] border-dashed bg-[#F1F5F9] px-3 py-2',
        isSelected
          ? 'border-blue-600 bg-blue-50/70 shadow-cardSelected'
          : isHighlighted
            ? 'border-blue-500 bg-white shadow-cardHover'
            : 'border-slate-400/90 hover:-translate-y-[1px] hover:border-slate-500 hover:bg-white',
        isDimmed ? 'opacity-[0.16]' : 'opacity-100',
      ].join(' ')}
    >
      <AllHandles />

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
