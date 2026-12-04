export type ZoomLod = 'macro' | 'standard' | 'detail';

export const ZOOM_LOD_THRESHOLDS = {
  macroMax: 0.72,
  detailMin: 1.08,
} as const;

export const ZOOM_LOD_PRESETS: Record<ZoomLod, { zoom: number; label: string; hint: string }> = {
  macro: { zoom: 0.6, label: '全景', hint: '宏观大字地标与主干流向' },
  standard: { zoom: 0.86, label: '标准', hint: '标准投研卡片与层级视图' },
  detail: { zoom: 1.22, label: '细节', hint: '原地展开主供产品与连线标签' },
};

export function getZoomLod(zoom: number): ZoomLod {
  if (zoom < ZOOM_LOD_THRESHOLDS.macroMax) return 'macro';
  if (zoom >= ZOOM_LOD_THRESHOLDS.detailMin) return 'detail';
  return 'standard';
}
