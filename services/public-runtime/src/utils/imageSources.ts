import {
  LCP_DERIVATIVE_FALLBACK_WIDTH,
  LCP_DERIVATIVE_WIDTHS,
  LCP_IMAGE_SIZES,
} from '@localpulse/api-contracts';

export interface PosterImageSources {
  src: string;
  srcSet?: string;
  sizes?: string;
}

interface PosterImageSourceOptions {
  enableTransform?: boolean;
  useDerivatives?: boolean;
}

// Widths + sizes are the single source of truth in
// `@localpulse/api-contracts/seo/preload`; the backend head-snippet
// builder reads the same constants so the preload `imagesrcset` /
// `imagesizes` stay byte-equal to the `<img>` `srcset` / `sizes` we
// emit here.
const DEFAULT_GRID_WIDTHS = LCP_DERIVATIVE_WIDTHS;
const DEFAULT_GRID_FALLBACK_WIDTH = LCP_DERIVATIVE_FALLBACK_WIDTH;
const DERIVATIVE_DIRNAME = 'derivatives';
const GRID_SIZES = LCP_IMAGE_SIZES;

const POSTER_DERIVATIVES_ENABLED = import.meta.env.VITE_POSTER_DERIVATIVES === 'true';

export function posterDerivativesEnabled(): boolean {
  return POSTER_DERIVATIVES_ENABLED;
}

/**
 * Extract the object path from a poster URL.
 *
 * For R2 public URLs the object key is the URL pathname (leading slash stripped).
 * For relative paths the pathname is used directly.
 */
function extractObjectPath(url: URL): string | null {
  const path = url.pathname.replace(/^\/+/, '');
  return path || null;
}

function buildDerivativeUrl(base: URL, objectPath: string, width: number): string {
  const segments = objectPath.split('/');
  if (segments.length < 2) {
    // Not enough segments for derivative path — fall back to original
    return base.toString();
  }
  const filename = segments.at(-1) ?? '';
  const parent = segments.slice(0, -1).join('/');
  const stem = filename.replace(/\.[^.]*$/, '');
  const webpFilename = `${stem || filename}.webp`;
  const derivativePath = `/${parent}/${DERIVATIVE_DIRNAME}/${width}/${webpFilename}`;
  return new URL(derivativePath, base.origin).toString();
}

export function buildPosterGridSources(
  posterUrl: string,
  options: PosterImageSourceOptions = {}
): PosterImageSources {
  const fallback = { src: posterUrl };
  const derivativesEnabled = options.useDerivatives ?? POSTER_DERIVATIVES_ENABLED;
  const transformEnabled = options.enableTransform ?? derivativesEnabled;

  if (!transformEnabled) {
    return fallback;
  }

  try {
    const url = new URL(posterUrl, window.location.origin);
    const objectPath = extractObjectPath(url);

    if (!objectPath) {
      return fallback;
    }

    if (derivativesEnabled) {
      const srcSet = DEFAULT_GRID_WIDTHS
        .map((width) => `${buildDerivativeUrl(url, objectPath, width)} ${width}w`)
        .join(', ');
      return {
        src: buildDerivativeUrl(url, objectPath, DEFAULT_GRID_FALLBACK_WIDTH),
        srcSet,
        sizes: GRID_SIZES,
      };
    }

    return fallback;
  } catch {
    // If URL parsing fails, fall back to the original URL to avoid breaking image rendering.
    return fallback;
  }
}
