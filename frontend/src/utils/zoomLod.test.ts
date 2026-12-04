import { describe, expect, it } from 'vitest';
import { ZOOM_LOD_PRESETS, getZoomLod } from './zoomLod';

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
