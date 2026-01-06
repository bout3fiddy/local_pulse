import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';
import { buildPosterGridSources } from './imageSources';

const SUPABASE_BASE = 'https://example.supabase.co';
const SUPABASE_PUBLIC_PATH = '/storage/v1/object/public/posters/sample.jpg';
const SUPABASE_PUBLIC_URL = `${SUPABASE_BASE}${SUPABASE_PUBLIC_PATH}`;
const NON_SUPABASE_URL = 'https://images.example.com/poster.jpg';

const RENDER_PATH_FRAGMENT = '/storage/v1/render/image/public/';
const DERIVATIVE_PATH_FRAGMENT = '/storage/v1/object/public/posters/derivatives/';
const WIDTH_PARAM = 'width';
const HEIGHT_PARAM = 'height';
const RESIZE_PARAM = 'resize';
const QUALITY_PARAM = 'quality';
const EXPECTED_WIDTHS = new Set(['320', '480', '640', '800']);
const EXPECTED_RESIZE = 'cover';
const EXPECTED_ASPECT_WIDTH = 2;
const EXPECTED_ASPECT_HEIGHT = 3;
const EXPECTED_FALLBACK_WIDTH = 640;

function assertValidRenderedUrl(url: string): void {
  const parsed = new URL(url);
  expect(parsed.pathname).toContain(RENDER_PATH_FRAGMENT);
  const width = parsed.searchParams.get(WIDTH_PARAM);
  expect(width).not.toBeNull();
  expect(EXPECTED_WIDTHS.has(width as string)).toBe(true);
  const height = parsed.searchParams.get(HEIGHT_PARAM);
  expect(height).not.toBeNull();
  const numericWidth = Number.parseInt(width ?? '', 10);
  const numericHeight = Number.parseInt(height ?? '', 10);
  expect(Number.isFinite(numericWidth)).toBe(true);
  expect(Number.isFinite(numericHeight)).toBe(true);
  const expectedHeight = Math.round(
    (numericWidth * EXPECTED_ASPECT_HEIGHT) / EXPECTED_ASPECT_WIDTH
  );
  expect(numericHeight).toBe(expectedHeight);
  expect(parsed.searchParams.get(RESIZE_PARAM)).toBe(EXPECTED_RESIZE);
  expect(parsed.searchParams.has(QUALITY_PARAM)).toBe(true);
}

describe('buildPosterGridSources', () => {
  describe('with Image Transformation disabled (default)', () => {
    it('returns only src for Supabase public URLs', () => {
      const result = buildPosterGridSources(SUPABASE_PUBLIC_URL, {
        enableTransform: false,
        useDerivatives: false,
      });

      expect(result.src).toBe(SUPABASE_PUBLIC_URL);
      expect(result.srcSet).toBeUndefined();
      expect(result.sizes).toBeUndefined();
    });

    it('returns only src for non-Supabase URLs', () => {
      const result = buildPosterGridSources(NON_SUPABASE_URL);

      expect(result.src).toBe(NON_SUPABASE_URL);
      expect(result.srcSet).toBeUndefined();
      expect(result.sizes).toBeUndefined();
    });
  });

  describe('with Image Transformation enabled', () => {
    it('builds responsive sources for Supabase public URLs', () => {
      const result = buildPosterGridSources(SUPABASE_PUBLIC_URL, {
        enableTransform: true,
        useDerivatives: false,
      });

      expect(result.src).toContain(RENDER_PATH_FRAGMENT);
      expect(result.srcSet).toBeTruthy();
      expect(result.sizes).toBeTruthy();

      const parsedSrc = new URL(result.src);
      expect(parsedSrc.searchParams.get(WIDTH_PARAM)).toBe(String(EXPECTED_FALLBACK_WIDTH));
      assertValidRenderedUrl(result.src);

      const srcSetEntries = result.srcSet?.split(',') ?? [];
      expect(srcSetEntries.length).toBeGreaterThan(0);
      srcSetEntries.forEach((entry) => {
        const [url] = entry.trim().split(' ');
        assertValidRenderedUrl(url);
      });
    });

    it('keeps non-Supabase URLs unchanged', () => {
      const result = buildPosterGridSources(NON_SUPABASE_URL, { enableTransform: true });

      expect(result.src).toBe(NON_SUPABASE_URL);
      expect(result.srcSet).toBeUndefined();
      expect(result.sizes).toBeUndefined();
    });
  });

  describe('with Poster Derivatives enabled', () => {
    it('builds derivative sources for Supabase public URLs', () => {
      const result = buildPosterGridSources(SUPABASE_PUBLIC_URL, {
        enableTransform: true,
        useDerivatives: true,
      });

      expect(result.src).toContain(DERIVATIVE_PATH_FRAGMENT);
      expect(result.srcSet).toBeTruthy();
      expect(result.sizes).toBeTruthy();

      const parsedSrc = new URL(result.src);
      expect(parsedSrc.pathname).toContain(`/derivatives/${EXPECTED_FALLBACK_WIDTH}/`);

      const srcSetEntries = result.srcSet?.split(',') ?? [];
      srcSetEntries.forEach((entry) => {
        const [url] = entry.trim().split(' ');
        const parsed = new URL(url);
        expect(parsed.pathname).toContain(DERIVATIVE_PATH_FRAGMENT);
      });
    });
  });
});
