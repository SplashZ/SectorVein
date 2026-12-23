import { useStore, type Node, type NodeProps } from '@xyflow/react';
import { BarChart3, ChevronDown, ChevronUp, Crown, ZoomIn } from 'lucide-react';
import {
  clamp,
  computeAutoFitFontSize,
  getAdaptiveTextScale,
} from '../../utils/zoomLod';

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
  onCompareSegment?: (segmentTitle: string) => void;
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

function useQuantizedZoom(): number {
  return useStore((s) => Math.round(s.transform[2] * 50) / 50);
}

export function BandBackdropNode({ data }: NodeProps<Node<BandBackdropData>>) {
  const zoom = useQuantizedZoom();
  const palette = BAND_STYLES[data.layerCode] ?? BAND_STYLES.midstream;
  const scale = getAdaptiveTextScale(zoom, 0.6, 0.92, 1.5);

  const titlePx = computeAutoFitFontSize(data.title, {
    basePx: 14.5,
    zoom,
    availableWidthPx: Math.max(data.width - 280, 280),
    minPx: 13,
    maxPx: 22,
    exponent: 0.6,
  });
  const pillPx = clamp(12 * scale, 12, 15);

  return (
    <div
      data-band-header="true"
      style={{
        width: data.width,
        height: data.height,
        backgroundColor: palette.bg,
        borderColor: palette.border,
      }}
      className="pointer-events-none select-none rounded-2xl border px-6 pt-3"
    >
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <span
            data-adaptive-text="true"
            style={{ color: palette.titleColor, fontSize: `${titlePx}px` }}
            className="whitespace-nowrap font-bold leading-tight tracking-wide"
          >
            {data.title}
          </span>
          <span
            style={{
              backgroundColor: palette.pillBg,
              color: palette.titleColor,
              fontSize: `${pillPx.toFixed(1)}px`,
            }}
            className="tabular-nums whitespace-nowrap rounded-full px-2.5 py-0.5 font-semibold"
          >
            共 {data.count} 节点
          </span>
        </div>

        {data.coreCount > 0 && (
          <span
            style={{ fontSize: `${clamp(12 * scale, 12, 14.5).toFixed(1)}px` }}
            className="inline-flex items-center gap-1 whitespace-nowrap rounded-full border border-amber-200/90 bg-amber-50/90 px-2.5 py-0.5 font-semibold text-amber-800"
          >
            <Crown className="h-3.5 w-3.5 shrink-0 text-amber-500" />
            核心龙头 {data.coreCount} 家
          </span>
        )}
      </div>
    </div>
  );
}

export function SegmentBackdropNode({ data }: NodeProps<Node<SegmentBackdropData>>) {
  const zoom = useQuantizedZoom();
  const canToggle = data.totalCount > 3;
  const scale = getAdaptiveTextScale(zoom, 0.52, 0.92, 1.4);

  // Width is 288px (264px card + 24px pad); reserve ~78px for count pill + zoom icon + padding
  const titlePx = computeAutoFitFontSize(data.title, {
    basePx: 13,
    zoom,
    availableWidthPx: Math.max(data.width - 82, 160),
    minPx: 12,
    maxPx: 17,
    exponent: 0.52,
  });
  const countPx = clamp(12 * scale, 12, 14);

  return (
    <div
      data-segment-header="true"
      style={{
        width: data.width,
        height: data.height,
      }}
      className="pointer-events-none relative select-none rounded-xl border border-slate-300/65 bg-white/70 px-3 pt-1.5"
    >
      {/* Clickable segment header flies camera smoothly into detail view of this segment */}
      <div className="pointer-events-auto nodrag nopan flex w-full items-center justify-between gap-1">
        <button
          type="button"
          title="点击放大聚焦该细分赛道"
          onClick={(e) => {
            e.stopPropagation();
            data.onFocusSegment?.(data.segmentKey);
          }}
          className="group flex min-w-0 flex-1 items-center justify-between gap-1.5 rounded-md px-0.5 py-0.5 text-left transition hover:bg-blue-50/70"
        >
          <span className="flex min-w-0 items-center gap-1 font-semibold tracking-wide text-slate-700 transition-colors group-hover:text-blue-700">
            <span
              data-adaptive-text="true"
              style={{ fontSize: `${titlePx}px` }}
              className="truncate whitespace-nowrap leading-tight"
            >
              {data.title}
            </span>
            <ZoomIn className="h-3.5 w-3.5 shrink-0 text-blue-500 opacity-0 transition group-hover:opacity-100" />
          </span>
          <span
            style={{ fontSize: `${countPx.toFixed(1)}px` }}
            className="tabular-nums shrink-0 whitespace-nowrap font-medium text-slate-400"
          >
            {data.totalCount} 家
          </span>
        </button>

        {data.onCompareSegment && !data.title.includes('非上市') && (
          <button
            type="button"
            data-testid={`segment-comps-btn-${data.title}`}
            title={`横向对比「${data.title}」同环节标的`}
            onClick={(e) => {
              e.stopPropagation();
              data.onCompareSegment?.(data.title);
            }}
            className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded border border-transparent text-slate-400 transition hover:border-blue-200 hover:bg-blue-50 hover:text-blue-700"
          >
            <BarChart3 className="h-3 w-3" />
          </button>
        )}
      </div>

      {canToggle && data.onToggleExpand && (
        <div className="pointer-events-auto absolute bottom-2 left-3 right-3 flex justify-center">
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              data.onToggleExpand?.(data.segmentKey);
            }}
            style={{ fontSize: `${clamp(12 * scale, 12, 13.5).toFixed(1)}px` }}
            className="nodrag nopan inline-flex h-6 w-full items-center justify-center gap-1 whitespace-nowrap rounded-lg border border-slate-200/90 bg-white/95 font-medium text-ink-secondary shadow-xs transition hover:border-blue-300 hover:text-blue-700"
          >
            {data.isExpanded ? (
              <>
                <ChevronUp className="h-3.5 w-3.5 shrink-0" />
                收起至 Top 3
              </>
            ) : (
              <>
                <ChevronDown className="h-3.5 w-3.5 shrink-0" />
                展开其余 +{data.hiddenCount} 家
              </>
            )}
          </button>
        </div>
      )}
    </div>
  );
}
