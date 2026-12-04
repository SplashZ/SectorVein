import { useStore, type Node, type NodeProps } from '@xyflow/react';
import { ChevronDown, ChevronUp, Crown, ZoomIn } from 'lucide-react';
import { getZoomLod } from '../../utils/zoomLod';

export interface BandBackdropData extends Record<string, unknown> {
  layerCode: string;
  title: string;
  count: number;
  coreCount: number;
  width: number;
  height: number;
}

export interface SegmentBackdropData extends Record<string, unknown> {
  segmentKey: string;
  layerCode: string;
  title: string;
  totalCount: number;
  visibleCount: number;
  hiddenCount: number;
  isExpanded: boolean;
  width: number;
  height: number;
  onToggleExpand?: (segmentKey: string) => void;
  onFocusSegment?: (segmentKey: string) => void;
}

const BAND_STYLES: Record<string, { bg: string; border: string; titleColor: string; pillBg: string }> = {
  upstream: {
    bg: 'rgba(239, 246, 255, 0.58)',
    border: 'rgba(191, 219, 254, 0.85)',
    titleColor: '#1E40AF',
    pillBg: 'rgba(219, 234, 254, 0.9)',
  },
  midstream: {
    bg: 'rgba(248, 250, 252, 0.84)',
    border: 'rgba(203, 213, 225, 0.9)',
    titleColor: '#0F172A',
    pillBg: 'rgba(226, 232, 240, 0.9)',
  },
  downstream: {
    bg: 'rgba(236, 253, 245, 0.56)',
    border: 'rgba(167, 243, 208, 0.85)',
    titleColor: '#065F46',
    pillBg: 'rgba(209, 250, 229, 0.9)',
  },
};

export function BandBackdropNode({ data }: NodeProps<Node<BandBackdropData>>) {
  const lod = useStore((s) => getZoomLod(s.transform[2]));
  const palette = BAND_STYLES[data.layerCode] ?? BAND_STYLES.midstream;
  const isMacro = lod === 'macro';

  return (
    <div
      style={{
        width: data.width,
        height: data.height,
        backgroundColor: palette.bg,
        borderColor: palette.border,
      }}
      className="pointer-events-none select-none rounded-2xl border px-6 pt-3"
    >
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <span
            style={{ color: palette.titleColor }}
            className={`font-semibold tracking-wide transition-all ${
              isMacro ? 'text-[17px] font-bold' : 'text-[13px]'
            }`}
          >
            {data.title}
          </span>
          <span
            style={{ backgroundColor: palette.pillBg, color: palette.titleColor }}
            className={`tabular-nums rounded-full px-2 py-0.5 font-semibold ${
              isMacro ? 'text-[12px]' : 'text-[11px]'
            }`}
          >
            共 {data.count} 节点
          </span>
        </div>

        {data.coreCount > 0 && (
          <span
            className={`inline-flex items-center gap-1 rounded-full border border-amber-200/90 bg-amber-50/90 px-2 py-0.5 font-semibold text-amber-800 ${
              isMacro ? 'text-[12px]' : 'text-[10px]'
            }`}
          >
            <Crown className={`${isMacro ? 'h-3 w-3' : 'h-2.5 w-2.5'} text-amber-500`} />
            核心龙头 {data.coreCount} 家
          </span>
        )}
      </div>
    </div>
  );
}

export function SegmentBackdropNode({ data }: NodeProps<Node<SegmentBackdropData>>) {
  const lod = useStore((s) => getZoomLod(s.transform[2]));
  const canToggle = data.totalCount > 3;
  const isMacro = lod === 'macro';

  return (
    <div
      style={{
        width: data.width,
        height: data.height,
      }}
      className="pointer-events-none relative select-none rounded-xl border border-slate-300/65 bg-white/70 px-3 pt-1.5"
    >
      {/* Clickable segment header flies camera smoothly into detail view of this segment */}
      <button
        type="button"
        title="点击放大聚焦该细分赛道"
        onClick={(e) => {
          e.stopPropagation();
          data.onFocusSegment?.(data.segmentKey);
        }}
        className="pointer-events-auto nodrag nopan group flex w-full items-center justify-between rounded-md px-0.5 py-0.5 text-left transition hover:bg-blue-50/70"
      >
        <span
          className={`flex items-center gap-1 truncate font-semibold tracking-wide transition-colors group-hover:text-blue-700 ${
            isMacro ? 'text-[13.5px] font-bold text-slate-700' : 'text-[11px] text-slate-600'
          }`}
        >
          <span className="truncate">{data.title}</span>
          <ZoomIn className="h-3 w-3 shrink-0 text-blue-500 opacity-0 transition group-hover:opacity-100" />
        </span>
        <span
          className={`tabular-nums shrink-0 font-medium text-slate-400 ${
            isMacro ? 'text-[12px]' : 'text-[10px]'
          }`}
        >
          {data.totalCount} 家
        </span>
      </button>

      {canToggle && data.onToggleExpand && (
        <div className="pointer-events-auto absolute bottom-2 left-3 right-3 flex justify-center">
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              data.onToggleExpand?.(data.segmentKey);
            }}
            className="nodrag nopan inline-flex h-6 w-full items-center justify-center gap-1 rounded-lg border border-slate-200/90 bg-white/95 text-[10px] font-medium text-ink-secondary shadow-xs transition hover:border-blue-300 hover:text-blue-700"
          >
            {data.isExpanded ? (
              <>
                <ChevronUp className="h-3 w-3" />
                收起至 Top 3
              </>
            ) : (
              <>
                <ChevronDown className="h-3 w-3" />
                展开其余 +{data.hiddenCount} 家
              </>
            )}
          </button>
        </div>
      )}
    </div>
  );
}
