import { MOBILE_BREAKPOINT } from '@/design-system/hooks/useMobile';

const DEFAULT_MAX_ROWS_PER_PAGE = 3;
const MOBILE_PORTRAIT_MAX_ROWS_PER_PAGE = 10;
const MOBILE_LANDSCAPE_MAX_ROWS_PER_PAGE = 3;
// Keep these in sync with the `.poster-masonry` media query breakpoints in `services/public-runtime/src/styles/index.css`.
const POSTER_GRID_BREAKPOINTS = {
  sm: 0,
  md: 900,
  lg: 1200,
  xl: 1500,
} as const;

const MASONRY_ROW_HEIGHT_VAR = '--masonry-row-height';
const MASONRY_GAP_VAR = '--masonry-gap';
const MASONRY_MIN_SPAN = 1;
const MASONRY_FALLBACK_ROW_HEIGHT = 8;
const MASONRY_FALLBACK_GAP = 16;

export function getPosterMasonryColumnCount(
  viewportWidth: number,
  isLandscape = false
): number {
  if (isLandscape && viewportWidth < POSTER_GRID_BREAKPOINTS.md) {
    return 3;
  }
  if (viewportWidth >= POSTER_GRID_BREAKPOINTS.xl) return 4;
  if (viewportWidth >= POSTER_GRID_BREAKPOINTS.lg) return 4;
  if (viewportWidth >= POSTER_GRID_BREAKPOINTS.md) return 3;
  return 2;
}

export function getPosterGridRowsPerPage(viewportWidth: number, isLandscape: boolean): number {
  if (!isLandscape && viewportWidth < MOBILE_BREAKPOINT) {
    return MOBILE_PORTRAIT_MAX_ROWS_PER_PAGE;
  }
  if (isLandscape && viewportWidth < POSTER_GRID_BREAKPOINTS.md) {
    return MOBILE_LANDSCAPE_MAX_ROWS_PER_PAGE;
  }
  return DEFAULT_MAX_ROWS_PER_PAGE;
}

export function getPosterGridItemsPerPageForViewport(
  viewportWidth: number,
  isLandscape: boolean
): number {
  const columns = getPosterMasonryColumnCount(viewportWidth, isLandscape);
  const rows = getPosterGridRowsPerPage(viewportWidth, isLandscape);
  return columns * rows;
}

export function clampPaginationPage(page: number, totalPages: number): number {
  return Math.max(1, Math.min(page, totalPages));
}

export function getPaginatedItems<T>(items: T[], page: number, itemsPerPage: number): T[] {
  if (itemsPerPage <= 0) return items;
  const start = (page - 1) * itemsPerPage;
  return items.slice(start, start + itemsPerPage);
}

export interface MasonryMetrics {
  rowHeight: number;
  rowGap: number;
}

export function calculateMasonrySpan(height: number, metrics: MasonryMetrics): number {
  const denominator = metrics.rowHeight + metrics.rowGap;
  if (denominator <= 0) return MASONRY_MIN_SPAN;
  return Math.max(MASONRY_MIN_SPAN, Math.ceil((height + metrics.rowGap) / denominator));
}

export function getMasonryMetrics(container: Element): MasonryMetrics {
  const styles = getComputedStyle(container);
  const rowHeight = parseCssNumber(styles.getPropertyValue(MASONRY_ROW_HEIGHT_VAR));
  const rowGap = parseCssNumber(styles.getPropertyValue(MASONRY_GAP_VAR));

  return {
    rowHeight: rowHeight ?? MASONRY_FALLBACK_ROW_HEIGHT,
    rowGap: rowGap ?? MASONRY_FALLBACK_GAP,
  };
}

export function restoreScrollY(targetScrollY: number) {
  if (typeof window === 'undefined') return;

  const docEl = document.documentElement;
  const body = document.body;
  const prevDocBehavior = docEl.style.scrollBehavior;
  const prevBodyBehavior = body.style.scrollBehavior;

  docEl.style.scrollBehavior = 'auto';
  body.style.scrollBehavior = 'auto';
  window.scrollTo({ top: targetScrollY, left: 0, behavior: 'auto' });
  docEl.style.scrollBehavior = prevDocBehavior;
  body.style.scrollBehavior = prevBodyBehavior;
}

function parseCssNumber(value: string | null): number | null {
  if (!value) return null;
  const parsed = Number.parseFloat(value);
  return Number.isNaN(parsed) ? null : parsed;
}
