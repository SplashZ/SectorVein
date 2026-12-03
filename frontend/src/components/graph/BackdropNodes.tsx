import type { Node, NodeProps } from '@xyflow/react';

export interface LaneBackdropData extends Record<string, unknown> {
  layerCode: string;
  title: string;
  count: number;
  width: number;
  height: number;
}

export interface SegmentBackdropData extends Record<string, unknown> {
  layerCode: string;
  title: string;
  count: number;
  width: number;
  height: number;
}

const LANE_STYLES: Record<string, { bg: string; border: string; titleColor: string; pillBg: string }> = {
  upstream: {
    bg: 'rgba(239, 246, 255, 0.62)',
    border: 'rgba(191, 219, 254, 0.85)',
    titleColor: '#1E40AF',
    pillBg: 'rgba(219, 234, 254, 0.85)',
  },
  midstream: {
    bg: 'rgba(248, 250, 252, 0.82)',
    border: 'rgba(203, 213, 225, 0.88)',
    titleColor: '#0F172A',
    pillBg: 'rgba(226, 232, 240, 0.85)',
  },
  downstream: {
    bg: 'rgba(236, 253, 245, 0.58)',
    border: 'rgba(167, 243, 208, 0.85)',
    titleColor: '#065F46',
    pillBg: 'rgba(209, 250, 229, 0.85)',
  },
};

export function LaneBackdropNode({ data }: NodeProps<Node<LaneBackdropData>>) {
  const palette = LANE_STYLES[data.layerCode] ?? LANE_STYLES.midstream;
  return (
    <div
      style={{
        width: data.width,
        height: data.height,
        backgroundColor: palette.bg,
        borderColor: palette.border,
      }}
      className="pointer-events-none select-none rounded-2xl border px-5 pt-3.5"
    >
      <div className="flex items-center justify-between">
        <span
          style={{ color: palette.titleColor }}
          className="text-[13px] font-semibold tracking-wide"
        >
          {data.title}
        </span>
        <span
          style={{ backgroundColor: palette.pillBg, color: palette.titleColor }}
          className="tabular-nums rounded-full px-2 py-0.5 text-[11px] font-semibold"
        >
          {data.count}
        </span>
      </div>
    </div>
  );
}

export function SegmentBackdropNode({ data }: NodeProps<Node<SegmentBackdropData>>) {
  return (
    <div
      style={{
        width: data.width,
        height: data.height,
      }}
      className="pointer-events-none select-none rounded-xl border border-slate-300/65 bg-white/65 px-3.5 pt-2"
    >
      <div className="flex items-center justify-between">
        <span className="text-[11px] font-semibold tracking-wide text-slate-600">
          {data.title}
        </span>
        <span className="tabular-nums text-[10px] font-medium text-slate-400">
          {data.count} 家
        </span>
      </div>
    </div>
  );
}
