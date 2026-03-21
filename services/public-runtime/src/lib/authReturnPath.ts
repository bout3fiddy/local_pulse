const FALLBACK_AUTH_RETURN_PATH = '/';

const EXACT_ALLOWED_PATHS = new Set([
  '/',
  '/about',
  '/mcp-api',
  '/privacy',
  '/terms',
]);

const ROUTE_PATTERNS = [
  /^\/cities\/[^/?#]+\/?$/u,
  /^\/events\/e\/[^/?#]+\/?$/u,
  /^\/events\/[^/?#]+\/e\/[^/?#]+\/?$/u,
];

function isAllowedPathname(pathname: string): boolean {
  if (EXACT_ALLOWED_PATHS.has(pathname)) {
    return true;
  }

  return ROUTE_PATTERNS.some((pattern) => pattern.test(pathname));
}

export function normalizeAuthReturnPath(returnTo?: string | null): string {
  if (!returnTo) {
    return FALLBACK_AUTH_RETURN_PATH;
  }

  if (!returnTo.startsWith('/') || returnTo.startsWith('//')) {
    return FALLBACK_AUTH_RETURN_PATH;
  }

  try {
    const url = new URL(returnTo, 'https://localpulse.nl');
    if (!isAllowedPathname(url.pathname)) {
      return FALLBACK_AUTH_RETURN_PATH;
    }

    return `${url.pathname}${url.search}${url.hash}`;
  } catch {
    return FALLBACK_AUTH_RETURN_PATH;
  }
}
