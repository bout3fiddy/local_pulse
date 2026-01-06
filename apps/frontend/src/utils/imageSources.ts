export interface PosterImageSources {
  src: string;
  srcSet?: string;
  sizes?: string;
}

interface PosterImageSourceOptions {
  enableTransform?: boolean;
  useDerivatives?: boolean;
}

const SUPABASE_PUBLIC_PREFIX = '/storage/v1/object/public/';
const SUPABASE_RENDER_PREFIX = '/storage/v1/render/image/public/';
const DEFAULT_GRID_WIDTHS = [320, 480, 640, 800];
const DEFAULT_GRID_FALLBACK_WIDTH = DEFAULT_GRID_WIDTHS[2];
const DEFAULT_GRID_ASPECT_WIDTH = 2;
const DEFAULT_GRID_ASPECT_HEIGHT = 3;
const DEFAULT_GRID_RESIZE_MODE = 'cover';
const DEFAULT_GRID_QUALITY = 70;
const DERIVATIVE_DIRNAME = 'derivatives';
const GRID_SIZES = '(min-width: 1536px) 20vw, (min-width: 1280px) 25vw, (min-width: 1024px) 33vw, (min-width: 640px) 50vw, 100vw';

const IMAGE_TRANSFORM_ENABLED = import.meta.env.VITE_SUPABASE_IMAGE_TRANSFORM === 'true';
const POSTER_DERIVATIVES_ENABLED = import.meta.env.VITE_POSTER_DERIVATIVES === 'true';

function buildSupabaseRenderUrl(base: URL, objectPath: string, width: number): string {
  const height = Math.round((width * DEFAULT_GRID_ASPECT_HEIGHT) / DEFAULT_GRID_ASPECT_WIDTH);
  const renderUrl = new URL(`${SUPABASE_RENDER_PREFIX}${objectPath}`, base.origin);
  renderUrl.searchParams.set('width', width.toString());
  renderUrl.searchParams.set('height', height.toString());
  renderUrl.searchParams.set('resize', DEFAULT_GRID_RESIZE_MODE);
  renderUrl.searchParams.set('quality', DEFAULT_GRID_QUALITY.toString());
  return renderUrl.toString();
}

function buildSupabaseDerivativeUrl(base: URL, objectPath: string, width: number): string {
  const segments = objectPath.split('/');
  if (segments.length < 2) {
    return buildSupabaseRenderUrl(base, objectPath, width);
  }
  const filename = segments.at(-1) ?? '';
  const parent = segments.slice(0, -1).join('/');
  const derivativePath = `${parent}/${DERIVATIVE_DIRNAME}/${width}/${filename}`;
  return new URL(`${SUPABASE_PUBLIC_PREFIX}${derivativePath}`, base.origin).toString();
}

function extractSupabaseObjectPath(url: URL): string | null {
  const index = url.pathname.indexOf(SUPABASE_PUBLIC_PREFIX);
  if (index === -1) {
    const renderIndex = url.pathname.indexOf(SUPABASE_RENDER_PREFIX);
    if (renderIndex === -1) {
      return null;
    }
    return url.pathname.slice(renderIndex + SUPABASE_RENDER_PREFIX.length);
  }
  return url.pathname.slice(index + SUPABASE_PUBLIC_PREFIX.length);
}

export function buildPosterGridSources(
  posterUrl: string,
  options: PosterImageSourceOptions = {}
): PosterImageSources {
  const fallback = { src: posterUrl };
  const transformEnabled = options.enableTransform ?? IMAGE_TRANSFORM_ENABLED;
  const derivativesEnabled = options.useDerivatives ?? POSTER_DERIVATIVES_ENABLED;

  if (!transformEnabled) {
    return fallback;
  }

  try {
    const url = new URL(posterUrl, window.location.origin);
    const objectPath = extractSupabaseObjectPath(url);

    if (!objectPath) {
      return fallback;
    }

    if (derivativesEnabled) {
      const srcSet = DEFAULT_GRID_WIDTHS
        .map((width) => `${buildSupabaseDerivativeUrl(url, objectPath, width)} ${width}w`)
        .join(', ');
      return {
        src: buildSupabaseDerivativeUrl(url, objectPath, DEFAULT_GRID_FALLBACK_WIDTH),
        srcSet,
        sizes: GRID_SIZES,
      };
    }

    const srcSet = DEFAULT_GRID_WIDTHS
      .map((width) => `${buildSupabaseRenderUrl(url, objectPath, width)} ${width}w`)
      .join(', ');

    return {
      src: buildSupabaseRenderUrl(url, objectPath, DEFAULT_GRID_FALLBACK_WIDTH),
      srcSet,
      sizes: GRID_SIZES,
    };
  } catch {
    // If URL parsing fails, fall back to the original URL to avoid breaking image rendering.
    return fallback;
  }
}
