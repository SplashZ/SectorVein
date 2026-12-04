import { describe, expect, it } from 'vitest';
import {
  ZOOM_LOD_PRESETS,
  computeAutoFitFontSize,
  estimateTextEmWidth,
  getAdaptiveTextScale,
  getZoomLod,
} from './zoomLod';

describe('getZoomLod semantic zoom thresholds', () => {
  it('returns macro below 0.72', () => {
    expect(getZoomLod(0.45)).toBe('macro');
    expect(getZoomLod(0.6)).toBe('macro');
    expect(getZoomLod(0.719)).toBe('macro');
  });

  it('returns standard between 0.72 and 1.08', () => {
    expect(getZoomLod(0.72)).toBe('standard');
    expect(getZoomLod(0.86)).toBe('standard');
    expect(getZoomLod(1.079)).toBe('standard');
  });

  it('returns detail at or above 1.08', () => {
    expect(getZoomLod(1.08)).toBe('detail');
    expect(getZoomLod(1.22)).toBe('detail');
    expect(getZoomLod(1.5)).toBe('detail');
  });

  it('aligns presets cleanly with their respective LOD buckets', () => {
    expect(getZoomLod(ZOOM_LOD_PRESETS.macro.zoom)).toBe('macro');
    expect(getZoomLod(ZOOM_LOD_PRESETS.standard.zoom)).toBe('standard');
    expect(getZoomLod(ZOOM_LOD_PRESETS.detail.zoom)).toBe('detail');
  });
});

describe('adaptive canvas typography', () => {
  it('scales text inversely and monotonically with canvas zoom', () => {
    const sMacro = getAdaptiveTextScale(0.55);
    const sFit = getAdaptiveTextScale(0.82);
    const sOne = getAdaptiveTextScale(1.0);
    const sDetail = getAdaptiveTextScale(1.35);

    expect(sMacro).toBeGreaterThan(sFit);
    expect(sFit).toBeGreaterThan(sOne);
    expect(sOne).toBe(1);
    expect(sOne).toBeGreaterThan(sDetail);
  });

  it('auto-fits long titles and multi-line products inside card width without truncation', () => {
    const shortNamePx = computeAutoFitFontSize('华丰科技', {
      basePx: 14,
      zoom: 0.6,
      availableWidthPx: 130,
      maxPx: 20,
    });
    const longNamePx = computeAutoFitFontSize('中科曙光超算科技', {
      basePx: 14,
      zoom: 0.6,
      availableWidthPx: 130,
      maxPx: 20,
    });
    expect(shortNamePx).toBeGreaterThan(longNamePx);
    expect(estimateTextEmWidth('中科曙光超算科技') * longNamePx).toBeLessThanOrEqual(131);

    const longProduct = '高速背板连接器及 AI 服务器互联组件';
    const prodPx = computeAutoFitFontSize(longProduct, {
      basePx: 10.5,
      zoom: 1.22,
      availableWidthPx: 186,
      maxLines: 2,
      minPx: 8.5,
      maxPx: 11,
    });
    expect(prodPx).toBeGreaterThanOrEqual(8.5);
    expect(estimateTextEmWidth(longProduct) * prodPx).toBeLessThanOrEqual(186 * 2);
  });
});
