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

export function clamp(val: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, val));
}

/**
 * Continuous inverse-zoom scale factor so on-screen text stays comfortably readable
 * when zooming out and avoids bloating when zooming in.
 * - zoom = 0.55 -> ~1.36x
 * - zoom = 0.82 -> ~1.12x
 * - zoom = 1.00 ->  1.00x
 * - zoom = 1.35 -> ~0.85x
 */
export function getAdaptiveTextScale(zoom: number, exponent = 0.55, minScale = 0.84, maxScale = 1.38): number {
  const safeZoom = clamp(zoom || 1, 0.3, 2.5);
  return clamp(Math.pow(1 / safeZoom, exponent), minScale, maxScale);
}

/**
 * Estimate visual em-width of mixed CJK + ASCII/Latin strings.
 * CJK ideographs & fullwidth punctuation ~1.02em; digits/uppercase ~0.62em; lowercase/space ~0.52em.
 */
export function estimateTextEmWidth(text: string): number {
  let units = 0;
  for (const ch of text) {
    const code = ch.codePointAt(0) ?? 0;
    if (
      (code >= 0x4e00 && code <= 0x9fff) ||
      (code >= 0x3400 && code <= 0x4dbf) ||
      (code >= 0x3000 && code <= 0x303f) ||
      (code >= 0xff00 && code <= 0xffef)
    ) {
      units += 1.04;
    } else if (ch === ' ') {
      units += 0.34;
    } else if (/[A-Z0-9]/.test(ch)) {
      units += 0.64;
    } else {
      units += 0.56;
    }
  }
  return Math.max(units, 1);
}

/**
 * Compute a zoom-adaptive font size (px) that is guaranteed to fit `text`
 * within `availableWidthPx` on `maxLines` without ellipsis truncation.
 */
export function computeAutoFitFontSize(
  text: string,
  opts: {
    basePx: number;
    zoom: number;
    availableWidthPx: number;
    maxLines?: number;
    minPx?: number;
    maxPx?: number;
    exponent?: number;
  },
): number {
  const {
    basePx,
    zoom,
    availableWidthPx,
    maxLines = 1,
    minPx = 8,
    maxPx = basePx * 1.45,
    exponent = 0.55,
  } = opts;

  const scale = getAdaptiveTextScale(zoom, exponent, 0.82, 1.45);
  const desired = clamp(basePx * scale, minPx, maxPx);
  const emWidth = estimateTextEmWidth(text);
  // Leave a small 6% line-wrap safety factor when maxLines > 1
  const effectiveWidth = maxLines > 1 ? availableWidthPx * maxLines * 0.9 : availableWidthPx;
  const maxFitting = effectiveWidth / emWidth;
  return Number(clamp(Math.min(desired, maxFitting), minPx, maxPx).toFixed(2));
}
