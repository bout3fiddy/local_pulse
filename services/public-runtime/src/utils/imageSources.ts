export interface PosterImageSources {
  src: string;
  srcSet?: string;
  sizes?: string;
}

interface PosterImageSourceOptions {
  enableTransform?: boolean;
  useDerivatives?: boolean;
}

const DEFAULT_GRID_WIDTHS = [320, 480, 640];
const DEFAULT_GRID_FALLBACK_WIDTH = 480;
const DERIVATIVE_DIRNAME = 'derivatives';
const GRID_SIZES = '(min-width: 1536px) 20vw, (min-width: 1280px) 25vw, (min-width: 1024px) 33vw, (min-width: 640px) 50vw, 100vw';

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
