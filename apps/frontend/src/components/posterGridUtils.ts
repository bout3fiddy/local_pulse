const MOBILE_BREAKPOINT = 768;
const DEFAULT_MAX_ROWS_PER_PAGE = 3;
const MOBILE_PORTRAIT_MAX_ROWS_PER_PAGE = 10;
const MOBILE_LANDSCAPE_MAX_ROWS_PER_PAGE = 3;
// Keep these in sync with the `.poster-masonry` media query breakpoints in `apps/frontend/src/styles/index.css`.
const POSTER_GRID_BREAKPOINTS = {
  sm: 0,
  md: 900,
  lg: 1200,
  xl: 1500,
} as const;

export const MASONRY_ROW_HEIGHT_VAR = '--masonry-row-height';
export const MASONRY_GAP_VAR = '--masonry-gap';
export const MASONRY_MIN_SPAN = 1;
const MASONRY_FALLBACK_ROW_HEIGHT = 8;
const MASONRY_FALLBACK_GAP = 16;

export function getPosterMasonryColumnCount(
  viewportWidth: number,
  isLandscape = false
): number {
  if (isLandscape && viewportWidth < POSTER_GRID_BREAKPOINTS.md) {
    return 3;
  }
  if (viewportWidth >= POSTER_GRID_BREAKPOINTS.xl) return 5;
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

export type PaginationItem = number | 'ellipsis';

export function buildPaginationItems(totalPages: number, currentPage: number): PaginationItem[] {
  // For small page counts it's clearer to show everything.
  if (totalPages <= 8) {
    return Array.from({ length: totalPages }, (_, index) => index + 1);
  }

  const lastPages = [totalPages - 2, totalPages - 1, totalPages].filter((page) => page >= 1);
  const isNearStart = currentPage <= 3;
  const isNearEnd = currentPage >= totalPages - 2;

  const leftPages = (isNearStart || isNearEnd
    ? [1, 2, 3]
    : [currentPage - 1, currentPage, currentPage + 1]
  ).filter((page) => page >= 1 && page <= totalPages);

  const leftEnd = leftPages[leftPages.length - 1] ?? 1;
  const rightStart = lastPages[0] ?? totalPages;

  // Overlap or adjacent: show a continuous range (no ellipsis).
  if (leftEnd >= rightStart - 1) {
    const start = Math.min(leftPages[0] ?? 1, rightStart);
    return Array.from({ length: totalPages - start + 1 }, (_, index) => start + index);
  }

  // Only one page between: include it instead of "...".
  if (leftEnd === rightStart - 2) {
    return [...leftPages, leftEnd + 1, ...lastPages];
  }

  return [...leftPages, 'ellipsis', ...lastPages];
}

interface PosterPaginationScrollRestore {
  page: number;
  scrollY: number;
}

export interface PosterPaginationScrollMemory {
  clear: () => void;
  prepareRestore: (fromPage: number, toPage: number, currentScrollY: number) => void;
  consumeRestore: (page: number) => PosterPaginationScrollRestore | null;
}

export function createPosterPaginationScrollMemory(): PosterPaginationScrollMemory {
  const scrollYByPage = new Map<number, number>();
  let pendingRestore: PosterPaginationScrollRestore | null = null;

  return {
    clear: () => {
      scrollYByPage.clear();
      pendingRestore = null;
    },
    prepareRestore: (fromPage: number, toPage: number, currentScrollY: number) => {
      scrollYByPage.set(fromPage, currentScrollY);
      const targetScrollY = scrollYByPage.get(toPage) ?? currentScrollY;
      pendingRestore = { page: toPage, scrollY: targetScrollY };
    },
    consumeRestore: (page: number) => {
      if (!pendingRestore || pendingRestore.page !== page) {
        return null;
      }
      const restore = pendingRestore;
      pendingRestore = null;
      return restore;
    },
  };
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
