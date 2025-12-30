import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';
import { buildPosterGridSources } from './imageSources';

const SUPABASE_BASE = 'https://example.supabase.co';
const SUPABASE_PUBLIC_PATH = '/storage/v1/object/public/posters/sample.jpg';
const SUPABASE_PUBLIC_URL = `${SUPABASE_BASE}${SUPABASE_PUBLIC_PATH}`;
const NON_SUPABASE_URL = 'https://images.example.com/poster.jpg';

const RENDER_PATH_FRAGMENT = '/storage/v1/render/image/public/';
const WIDTH_PARAM = 'width';
const QUALITY_PARAM = 'quality';
const EXPECTED_WIDTHS = new Set(['320', '480', '640', '800']);

function assertValidRenderedUrl(url: string): void {
  const parsed = new URL(url);
  expect(parsed.pathname).toContain(RENDER_PATH_FRAGMENT);
  const width = parsed.searchParams.get(WIDTH_PARAM);
  expect(width).not.toBeNull();
  expect(EXPECTED_WIDTHS.has(width as string)).toBe(true);
  expect(parsed.searchParams.has(QUALITY_PARAM)).toBe(true);
}

describe('buildPosterGridSources', () => {
  describe('with Image Transformation disabled (default)', () => {
    it('returns only src for Supabase public URLs', () => {
      const result = buildPosterGridSources(SUPABASE_PUBLIC_URL);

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
});
