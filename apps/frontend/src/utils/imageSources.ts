export interface PosterImageSources {
  src: string;
  srcSet?: string;
  sizes?: string;
}

const SUPABASE_PUBLIC_PREFIX = '/storage/v1/object/public/';
const SUPABASE_RENDER_PREFIX = '/storage/v1/render/image/public/';
const DEFAULT_GRID_WIDTHS = [320, 480, 640, 800];
const DEFAULT_GRID_QUALITY = 70;
const GRID_SIZES = '(min-width: 1536px) 20vw, (min-width: 1280px) 25vw, (min-width: 1024px) 33vw, (min-width: 640px) 50vw, 100vw';

const IMAGE_TRANSFORM_ENABLED = import.meta.env.VITE_SUPABASE_IMAGE_TRANSFORM === 'true';

function buildSupabaseRenderUrl(base: URL, objectPath: string, width: number): string {
  const renderUrl = new URL(`${SUPABASE_RENDER_PREFIX}${objectPath}`, base.origin);
  renderUrl.searchParams.set('width', width.toString());
  renderUrl.searchParams.set('quality', DEFAULT_GRID_QUALITY.toString());
  return renderUrl.toString();
}

function extractSupabaseObjectPath(url: URL): string | null {
  const index = url.pathname.indexOf(SUPABASE_PUBLIC_PREFIX);
  if (index === -1) {
    return null;
  }
  return url.pathname.slice(index + SUPABASE_PUBLIC_PREFIX.length);
}

export function buildPosterGridSources(posterUrl: string): PosterImageSources {
  const fallback = { src: posterUrl };

  if (!IMAGE_TRANSFORM_ENABLED) {
    return fallback;
  }

  try {
    const url = new URL(posterUrl, window.location.origin);
    const objectPath = extractSupabaseObjectPath(url);

    if (!objectPath) {
      return fallback;
    }

    const srcSet = DEFAULT_GRID_WIDTHS
      .map((width) => `${buildSupabaseRenderUrl(url, objectPath, width)} ${width}w`)
      .join(', ');

    return {
      src: posterUrl,
      srcSet,
      sizes: GRID_SIZES,
    };
  } catch {
    // If URL parsing fails, fall back to the original URL to avoid breaking image rendering.
    return fallback;
  }
}
