/**
 * LCP image preload constants.
 *
 * Shared by the backend head-snippet builder
 * (`services/backend/src/services/seo/head-snippet.ts`) and the frontend
 * poster-grid source builder
 * (`services/public-runtime/src/utils/imageSources.ts`) so the responsive
 * `<link rel="preload">` emitted during SSR matches the `<img>` `sizes`
 * attribute rendered on the client. A mismatch caused the browser to
 * discard the preload and re-fetch during layout - visible as an LCP
 * regression on cold loads.
 */

/**
 * Derivative widths the poster grid ships at. Writing a new width here
 * changes both the preload `imagesrcset` and the grid `srcset` so they
 * stay in lockstep.
 */
export const LCP_DERIVATIVE_WIDTHS = [320, 480, 640] as const;

/**
 * The `imagesizes` attribute (and the poster grid's `sizes` attribute)
 * for the LCP poster. Mirrors the breakpoint ladder used in the
 * poster-grid CSS grid.
 */
export const LCP_IMAGE_SIZES =
  "(min-width: 1536px) 18vw, (min-width: 1280px) 22vw, " +
  "(min-width: 1024px) 30vw, (min-width: 640px) 45vw, 90vw";

/**
 * Fallback width used when the browser does not honour `srcset` - picks
 * the middle derivative. Kept adjacent to the constants that define it
 * so any future widths drive the fallback choice from one place.
 */
export const LCP_DERIVATIVE_FALLBACK_WIDTH = 480;
