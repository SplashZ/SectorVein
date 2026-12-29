import { Handle, Position, useStore, type Node, type NodeProps } from '@xyflow/react';
import { AlertTriangle, Cpu, Crown, GitBranch, Package, ShieldCheck } from 'lucide-react';
import type { Credibility, GraphNodeData, HeatmapMode, RelationTier, StatusTier } from '../../types/graph';
import { getEntityHeatmapVisual } from '../../utils/heatmapColors';
import {
  clamp,
  computeAutoFitFontSize,
  getAdaptiveTextScale,
  getZoomLod,
} from '../../utils/zoomLod';

export interface EntityNodeFlowData extends Record<string, unknown> {
  entity: GraphNodeData;
  isSelected: boolean;
  isHighlighted: boolean;
  isDimmed: boolean;
  heatmapMode?: HeatmapMode;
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

function useQuantizedZoom(): number {
  return useStore((s) => Math.round(s.transform[2] * 50) / 50);
}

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
    <span title={title} className="inline-flex shrink-0 items-center gap-[3px]">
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
  const zoom = useQuantizedZoom();
  const lod = getZoomLod(zoom);
  const { entity, isSelected, isDimmed } = data;
  const isMacro = lod === 'macro';
  const scale = getAdaptiveTextScale(zoom, 0.52, 0.9, 1.4);

  const macroTitlePx = computeAutoFitFontSize(entity.name, {
    basePx: 21,
    zoom,
    availableWidthPx: 240,
    minPx: 16,
    maxPx: 27,
  });
  const stdTitlePx = computeAutoFitFontSize(entity.name, {
    basePx: 18,
    zoom,
    availableWidthPx: 240,
    minPx: 15,
    maxPx: 21,
  });
  const subtitleText =
    entity.moat_tags.length > 0
      ? entity.moat_tags.slice(0, 3).join(' · ')
      : entity.industry || '产业链核心中枢';
  const subtitlePx = computeAutoFitFontSize(subtitleText, {
    basePx: 12,
    zoom,
    availableWidthPx: 240,
    minPx: 12,
    maxPx: 13.5,
  });

  return (
    <div
      data-entity-card="true"
      data-entity-id={entity.entity_id}
      data-zoom-lod={lod}
      style={{
        transition: 'opacity 220ms cubic-bezier(0.22, 1, 0.36, 1), transform 180ms ease, box-shadow 180ms ease',
      }}
      className={[
        'relative flex min-h-[126px] w-[276px] cursor-pointer flex-col rounded-[14px] bg-[#0F172A] px-4 py-3.5 text-white',
        isMacro ? 'items-center justify-center text-center' : 'justify-between',
        isSelected
          ? 'ring-2 ring-blue-500 ring-offset-2 ring-offset-[#F7F8FA] shadow-anchor'
          : 'border border-blue-400/45 shadow-anchor hover:border-blue-400/80',
        isDimmed ? 'opacity-25' : 'opacity-100',
      ].join(' ')}
    >
      <div className="pointer-events-none absolute inset-0 overflow-hidden rounded-[14px]">
        <div className="absolute -right-8 -top-8 h-24 w-24 rounded-full bg-blue-500/20 blur-2xl" />
      </div>
      <AllHandles />

      {isMacro ? (
        <>
          <div
            style={{ fontSize: `${clamp(12 * scale, 12, 15).toFixed(1)}px` }}
            className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full bg-blue-500/25 px-2.5 py-0.5 font-semibold text-blue-200"
          >
            <Cpu className="h-3.5 w-3.5 shrink-0" />
            核心锚点
          </div>
          <div
            data-adaptive-text="true"
            style={{ fontSize: `${macroTitlePx}px` }}
            className="mt-1.5 whitespace-nowrap font-extrabold leading-tight tracking-tight text-white"
          >
            {entity.name}
          </div>
        </>
      ) : (
        <>
          <div className="flex items-center justify-between">
            <span
              style={{ fontSize: `${clamp(12 * scale, 12, 13).toFixed(1)}px` }}
              className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full bg-blue-500/20 px-2.5 py-0.5 font-semibold tracking-wide text-blue-200"
            >
              <Cpu className="h-3 w-3 shrink-0" />
              核心锚点 · 产业链中枢
            </span>
            <span className="h-2 w-2 rounded-full bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.9)]" />
          </div>

          <div>
            <div
              data-adaptive-text="true"
              style={{ fontSize: `${stdTitlePx}px` }}
              className="whitespace-nowrap font-bold leading-tight tracking-tight text-white"
            >
              {entity.name}
            </div>
            <div
              data-adaptive-text="true"
              title={subtitleText}
              style={{ fontSize: `${subtitlePx}px` }}
              className="mt-1 truncate leading-snug text-slate-300"
            >
              {subtitleText}
            </div>
          </div>
        </>
      )}
    </div>
  );
}

export function StockEntityNode({ data }: NodeProps<Node<EntityNodeFlowData>>) {
  const zoom = useQuantizedZoom();
  const lod = getZoomLod(zoom);
  const { entity, isSelected, isHighlighted, isDimmed, heatmapMode = 'STANDARD' } = data;
  const tier = TIER_META[entity.relation_tier] ?? TIER_META.DIRECT;
  const cred = CREDIBILITY_DOT[entity.credibility] ?? CREDIBILITY_DOT.HIGH;
  const pct = formatPct(entity.market?.pct_chg);
  const heatmap = getEntityHeatmapVisual(entity, heatmapMode);

  const isLeader = entity.status_tier === 'CORE_LEADER';
  const isElastic = entity.status_tier === 'ELASTIC';
  const isMacro = lod === 'macro';
  const isDetail = lod === 'detail';

  const scale = getAdaptiveTextScale(zoom, 0.5, 0.9, 1.4);

  // Dimensions match graphLayout.ts (width 264px -> 238px inner usable width)
  // Native >= 12px typography so Chinese Windows Chrome/Edge min-font-size never breaks layout
  const minHeightClass = isLeader ? 'min-h-[122px]' : isElastic ? 'min-h-[106px]' : 'min-h-[114px]';
  const surfaceClass = isLeader
    ? 'bg-gradient-to-b from-white to-[#F8FAFF]'
    : isElastic
      ? 'bg-[#FAFBFC]'
      : 'bg-white';

  const borderShadowClass = isSelected
    ? 'border border-blue-600 shadow-cardSelected'
    : isHighlighted
      ? 'border border-blue-500/95 shadow-cardHover'
      : isLeader
        ? isMacro
          ? 'border-[1.5px] border-blue-400/90 shadow-[0_6px_18px_rgba(37,99,235,0.14)] hover:border-blue-500'
          : 'border border-blue-200/95 shadow-[0_4px_14px_rgba(37,99,235,0.08)] hover:border-blue-400 hover:shadow-cardHover'
        : isElastic
          ? 'border border-slate-200/80 shadow-xs hover:border-blue-300 hover:bg-white'
          : 'border border-slate-200/95 shadow-card hover:border-blue-300 hover:shadow-cardHover';

  const macroNamePx = computeAutoFitFontSize(entity.name, {
    basePx: isLeader ? 19 : isElastic ? 16.5 : 17.5,
    zoom,
    availableWidthPx: isLeader ? 170 : 230,
    minPx: 13,
    maxPx: 24,
  });
  const macroMetaPx = clamp(12.5 * scale, 12, 15.5);

  const stdNamePx = computeAutoFitFontSize(entity.name, {
    basePx: isLeader ? 15.5 : isElastic ? 14.5 : 15,
    zoom,
    availableWidthPx: isLeader ? 126 : 176,
    minPx: 12.5,
    maxPx: 17.5,
  });
  const metaPx = clamp(12 * scale, 12, 13.2);
  const detailProductText = entity.primary_product ?? '';
  const detailProductPx = detailProductText
    ? computeAutoFitFontSize(detailProductText, {
        basePx: 12,
        zoom,
        availableWidthPx: 218,
        maxLines: 2,
        minPx: 12,
        maxPx: 12.5,
      })
    : 12;

  return (
    <div
      data-entity-card="true"
      data-entity-id={entity.entity_id}
      data-status-tier={entity.status_tier}
      data-zoom-lod={lod}
      data-heatmap-mode={heatmapMode}
      style={{
        ...(heatmap.active && heatmap.cardBg
          ? {
              backgroundColor: heatmap.cardBg,
              backgroundImage: 'none',
              borderColor: isSelected ? '#2563EB' : heatmap.cardBorder ?? undefined,
            }
          : {}),
        transition:
          'opacity 220ms cubic-bezier(0.22, 1, 0.36, 1), transform 180ms ease, box-shadow 180ms ease, border-color 180ms ease, background-color 180ms ease',
      }}
      className={[
        'group relative flex w-[264px] cursor-pointer flex-col rounded-[10px] pl-3.5 pr-3',
        isMacro ? 'justify-center py-2.5' : 'justify-between py-2.5',
        minHeightClass,
        heatmap.active ? '' : surfaceClass,
        borderShadowClass,
        isDimmed ? 'opacity-[0.16]' : 'opacity-100',
      ].join(' ')}
    >
      {/* Decorative accent lines clipped inside their own rounded overlay so content is never clipped */}
      <div className="pointer-events-none absolute inset-0 overflow-hidden rounded-[9px]">
        {isLeader && (
          <div
            className={`absolute left-0 right-0 top-0 bg-gradient-to-r from-blue-600 via-indigo-500 to-amber-400 ${
              isMacro ? 'h-[3.5px]' : 'h-[2.5px]'
            }`}
          />
        )}
        <div
          style={{ backgroundColor: tier.accentBar }}
          className={`absolute bottom-1.5 left-0 ${isLeader ? 'top-2' : 'top-1.5'} ${
            isMacro ? 'w-[4px]' : 'w-[3px]'
          } rounded-r-full`}
        />
      </div>

      <AllHandles />

      {/* MACRO LOD: Zoom-adaptive high-contrast landmark typography */}
      {isMacro ? (
        <div className="flex flex-col items-start justify-center gap-2">
          <div className="flex w-full items-center justify-between gap-2">
            <span
              data-adaptive-text="true"
              style={{ fontSize: `${macroNamePx}px` }}
              className={`whitespace-nowrap leading-tight tracking-tight text-ink-primary ${
                isLeader
                  ? 'font-extrabold'
                  : isElastic
                    ? 'font-semibold text-slate-700'
                    : 'font-bold'
              }`}
            >
              {entity.name}
            </span>
            {isLeader && (
              <span
                style={{ fontSize: `${clamp(12 * scale, 12, 14).toFixed(1)}px` }}
                className="inline-flex shrink-0 items-center gap-0.5 whitespace-nowrap rounded-full border border-amber-300 bg-amber-50 px-2 py-0.5 font-bold text-amber-800"
              >
                <Crown className="h-3 w-3 shrink-0 text-amber-500" />
                核心
              </span>
            )}
          </div>
          <div className="flex w-full items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <BindingDots status={entity.status_tier} />
              <span
                data-adaptive-text="true"
                style={{ fontSize: `${macroMetaPx.toFixed(1)}px` }}
                className="whitespace-nowrap font-medium text-ink-secondary"
              >
                {tier.label} · {isLeader ? '龙头' : isElastic ? '弹性' : '骨干'}
              </span>
            </div>
            {heatmap.active && (
              <span
                className={`tabular-nums shrink-0 whitespace-nowrap rounded px-1.5 py-[1px] text-[12px] font-semibold leading-tight ${heatmap.metricPillClass}`}
              >
                {heatmap.metricText}
              </span>
            )}
          </div>
        </div>
      ) : (
        <>
          {/* STANDARD & DETAIL LOD: Row 1 */}
          <div className="flex items-center justify-between gap-1.5">
            <div className="flex items-center gap-1.5">
              <span
                data-adaptive-text="true"
                style={{ fontSize: `${stdNamePx}px` }}
                className={`whitespace-nowrap leading-tight text-ink-primary ${
                  isLeader ? 'font-bold' : 'font-semibold'
                }`}
              >
                {entity.name}
              </span>
              {isLeader && (
                <span className="inline-flex shrink-0 items-center gap-0.5 whitespace-nowrap rounded-full border border-amber-200/90 bg-amber-50 px-1.5 py-[1px] text-[12px] font-semibold leading-none text-amber-800">
                  <Crown className="h-3 w-3 shrink-0 text-amber-500" />
                  核心
                </span>
              )}
            </div>
            <span className="tabular-nums shrink-0 whitespace-nowrap text-[12px] font-medium text-ink-muted">
              {entity.stock_code}
            </span>
          </div>

          {/* Row 2: Binding dots + relation tier pill + credibility dot */}
          <div className="flex items-center justify-between gap-1.5">
            <div className="flex items-center gap-1.5">
              <BindingDots status={entity.status_tier} />
              <span
                style={{ fontSize: `${metaPx.toFixed(1)}px` }}
                className="whitespace-nowrap font-medium text-ink-muted"
              >
                {isLeader ? '核心龙头' : isElastic ? '弹性关联' : '骨干主力'}
              </span>
            </div>
            <div className="flex shrink-0 items-center gap-1.5">
              {entity.health_status === 'STALE' && (
                <span
                  data-health-badge="STALE"
                  title={
                    entity.health_reasons && entity.health_reasons.length > 0
                      ? `疑似失活待复核：${entity.health_reasons.join(' · ')}`
                      : '疑似失活待复核（点击查看原因或确认常驻）'
                  }
                  className="whitespace-nowrap rounded-full border border-amber-300/90 bg-amber-50 px-1.5 py-[1px] text-[11px] font-semibold leading-tight text-amber-800"
                >
                  待复核
                </span>
              )}
              <span
                style={{ fontSize: `${metaPx.toFixed(1)}px` }}
                className={`whitespace-nowrap rounded-full px-2 py-[1px] font-semibold leading-tight ${tier.pillClass}`}
              >
                {tier.label}
              </span>
              {entity.risk_badge && entity.risk_badge !== 'NONE' && (
                <span
                  data-risk-badge={entity.risk_badge}
                  title={entity.risk_badge_tip ?? '存在披露或退市红线风险提示'}
                  className="inline-flex shrink-0 items-center"
                >
                  <AlertTriangle
                    className={`h-3.5 w-3.5 ${
                      entity.risk_badge === 'PRE_ST_HIGH' ? 'text-rose-600' : 'text-amber-500'
                    }`}
                  />
                </span>
              )}
              <span
                title={cred.title}
                style={{ backgroundColor: cred.color }}
                className="h-2 w-2 shrink-0 rounded-full"
              />
            </div>
          </div>

          {/* Row 3: DETAIL wraps full primary supplied product without ellipsis; STANDARD shows market strip */}
          {isDetail && detailProductText ? (
            <div
              data-detail-product="true"
              data-adaptive-text="true"
              title={`主供产品：${detailProductText}${entity.moat_tags[0] ? ` · 壁垒：${entity.moat_tags[0]}` : ''}`}
              className="flex items-start gap-1.5 border-t border-blue-100/80 pt-1.5 font-medium text-blue-700"
            >
              <Package className="mt-[2px] h-3 w-3 shrink-0 text-blue-500" />
              <span
                style={{ fontSize: `${detailProductPx}px` }}
                className="break-words leading-[1.3]"
              >
                {detailProductText}
              </span>
            </div>
          ) : (
            <div
              style={{ fontSize: `${metaPx.toFixed(1)}px` }}
              className="flex items-center justify-between border-t border-slate-200/70 pt-1.5"
            >
              {heatmap.active ? (
                <>
                  <span className="whitespace-nowrap font-medium text-ink-secondary">
                    {heatmap.metricLabel}
                  </span>
                  <span
                    className={`tabular-nums whitespace-nowrap rounded px-1.5 py-[1px] font-semibold leading-tight ${heatmap.metricPillClass}`}
                  >
                    {heatmap.metricText}
                  </span>
                </>
              ) : entity.market ? (
                <>
                  <span className="tabular-nums whitespace-nowrap font-medium text-ink-secondary">
                    市值 {formatMarketCap(entity.market.total_mv)}
                  </span>
                  <span
                    className={`tabular-nums whitespace-nowrap rounded px-1.5 py-[1px] font-semibold leading-tight ${pct.className}`}
                  >
                    {pct.text}
                  </span>
                </>
              ) : (
                <>
                  <span className="inline-flex items-center gap-1 whitespace-nowrap text-ink-muted">
                    <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-emerald-600/80" />
                    {entity.products_count} 产品 · {entity.evidences_count} 证据
                  </span>
                  <span className="tabular-nums whitespace-nowrap rounded bg-slate-100/80 px-1.5 py-[1px] font-medium text-slate-400">
                    待同步
                  </span>
                </>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}

export function RelayEntityNode({ data }: NodeProps<Node<EntityNodeFlowData>>) {
  const zoom = useQuantizedZoom();
  const lod = getZoomLod(zoom);
  const { entity, isSelected, isHighlighted, isDimmed } = data;
  const isMacro = lod === 'macro';

  const namePx = computeAutoFitFontSize(entity.name, {
    basePx: isMacro ? 17 : 15,
    zoom,
    availableWidthPx: isMacro ? 168 : 136,
    minPx: 13,
    maxPx: 21,
  });
  const subText = [entity.industry ?? '生态中继实体', entity.moat_tags[0] ?? '整机生态伙伴']
    .filter(Boolean)
    .join(' · ');
  const subPx = computeAutoFitFontSize(subText, {
    basePx: 12,
    zoom,
    availableWidthPx: 236,
    maxLines: 2,
    minPx: 12,
    maxPx: 13,
  });

  return (
    <div
      data-entity-card="true"
      data-entity-id={entity.entity_id}
      data-zoom-lod={lod}
      style={{
        transition: 'opacity 220ms cubic-bezier(0.22, 1, 0.36, 1), transform 180ms ease, border-color 180ms ease',
      }}
      className={[
        'relative flex min-h-[92px] w-[264px] cursor-pointer flex-col rounded-[10px] border-[1.5px] border-dashed bg-[#F1F5F9] px-3.5 py-2.5',
        isMacro ? 'justify-center' : 'justify-between',
        isSelected
          ? 'border-blue-600 bg-blue-50/70 shadow-cardSelected'
          : isHighlighted
            ? 'border-blue-500 bg-white shadow-cardHover'
            : 'border-slate-400/90 hover:border-blue-400 hover:bg-white',
        isDimmed ? 'opacity-[0.16]' : 'opacity-100',
      ].join(' ')}
    >
      <AllHandles />

      <div className="flex items-center justify-between gap-2">
        <span
          data-adaptive-text="true"
          style={{ fontSize: `${namePx}px` }}
          className={`whitespace-nowrap leading-tight text-ink-primary ${isMacro ? 'font-bold' : 'font-semibold'}`}
        >
          {entity.name}
        </span>
        <span className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded bg-slate-200/80 px-1.5 py-0.5 text-[12px] font-medium leading-none text-slate-600">
          <GitBranch className="h-3 w-3 shrink-0" />
          {isMacro ? '中继' : '非上市中继'}
        </span>
      </div>
      {!isMacro && (
        <div
          data-adaptive-text="true"
          style={{ fontSize: `${subPx}px` }}
          className="break-words leading-snug text-ink-secondary"
        >
          {subText}
        </div>
      )}
    </div>
  );
}
