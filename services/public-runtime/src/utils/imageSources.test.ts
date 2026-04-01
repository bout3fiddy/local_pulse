import { describe, expect, it } from 'vitest';
import { buildPosterGridSources } from './imageSources';

const R2_BASE = 'https://cdn.localpulse.nl';
const R2_PUBLIC_PATH = '/accepted/sample.jpg';
const R2_PUBLIC_URL = `${R2_BASE}${R2_PUBLIC_PATH}`;
const NON_STORAGE_URL = 'https://images.example.com/poster.jpg';

const DERIVATIVE_PATH_FRAGMENT = '/accepted/derivatives/';
const EXPECTED_FALLBACK_WIDTH = 480;

describe('buildPosterGridSources', () => {
  describe('with derivatives disabled (default)', () => {
    it('returns only src for R2 public URLs', () => {
      const result = buildPosterGridSources(R2_PUBLIC_URL, {
        enableTransform: false,
        useDerivatives: false,
      });

      expect(result.src).toBe(R2_PUBLIC_URL);
      expect(result.srcSet).toBeUndefined();
      expect(result.sizes).toBeUndefined();
    });

    it('returns only src for non-storage URLs', () => {
      const result = buildPosterGridSources(NON_STORAGE_URL, {
        enableTransform: false,
        useDerivatives: false,
      });

      expect(result.src).toBe(NON_STORAGE_URL);
      expect(result.srcSet).toBeUndefined();
      expect(result.sizes).toBeUndefined();
    });
  });

  describe('with Poster Derivatives enabled', () => {
    it('builds derivative sources for R2 public URLs with .webp extension', () => {
      const result = buildPosterGridSources(R2_PUBLIC_URL, {
        enableTransform: true,
        useDerivatives: true,
      });

      expect(result.src).toContain(DERIVATIVE_PATH_FRAGMENT);
      expect(result.srcSet).toBeTruthy();
      expect(result.sizes).toBeTruthy();

      const parsedSrc = new URL(result.src);
      expect(parsedSrc.pathname).toContain(`/derivatives/${EXPECTED_FALLBACK_WIDTH}/`);
      expect(parsedSrc.pathname).toMatch(/\.webp$/);

      const srcSetEntries = result.srcSet?.split(',') ?? [];
      expect(srcSetEntries.length).toBe(3);
      srcSetEntries.forEach((entry) => {
        const [url] = entry.trim().split(' ');
        const parsed = new URL(url);
        expect(parsed.pathname).toContain(DERIVATIVE_PATH_FRAGMENT);
        expect(parsed.pathname).toMatch(/\.webp$/);
      });
    });

    it('returns fallback for single-segment paths', () => {
      const singleSegmentUrl = `${R2_BASE}/poster.jpg`;
      const result = buildPosterGridSources(singleSegmentUrl, {
        enableTransform: true,
        useDerivatives: true,
      });

      // Single-segment path can't form derivatives — falls back to original base URL
      expect(result.src).toBeTruthy();
    });
  });

  describe('with transform enabled but derivatives disabled', () => {
    it('returns fallback (no server-side transforms in R2)', () => {
      const result = buildPosterGridSources(R2_PUBLIC_URL, {
        enableTransform: true,
        useDerivatives: false,
      });

      expect(result.src).toBe(R2_PUBLIC_URL);
      expect(result.srcSet).toBeUndefined();
    });
  });
});
