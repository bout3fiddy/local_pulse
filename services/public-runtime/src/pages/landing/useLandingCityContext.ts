import { createSignal, onMount, onCleanup } from 'solid-js';
import type { Accessor } from 'solid-js';
import { buildCityPath, getCitySlugFromPath } from '@/utils/cityContext';

const EVENT_HISTORY_STATE_KEY = 'lpEvent';

function normalizePathname(pathname: string): string {
  if (pathname.length > 1 && pathname.endsWith('/')) {
    return pathname.slice(0, -1);
  }
  return pathname;
}

function buildCityNavigationHistoryState(state: unknown): Record<string, unknown> | null {
  if (!state || typeof state !== 'object') {
    return null;
  }

  const nextState = { ...(state as Record<string, unknown>) };
  delete nextState[EVENT_HISTORY_STATE_KEY];

  if (Object.keys(nextState).length === 0) {
    return null;
  }
  return nextState;
}

export function useLandingCityContext(isBrowser: boolean): {
  cityContextSlug: Accessor<string | null>;
  setCityContextSlug: (slug: string | null) => void;
  handleCityContextChange: (nextCitySlug: string | null) => void;
} {
  const initialCityContextSlug = isBrowser
    ? getCitySlugFromPath(window.location.pathname)
    : null;
  const [cityContextSlug, setCityContextSlug] = createSignal<string | null>(initialCityContextSlug);

  onMount(() => {
    if (!isBrowser) return;
    const syncCityContextFromLocation = () => {
      setCityContextSlug(getCitySlugFromPath(window.location.pathname));
    };
    window.addEventListener('popstate', syncCityContextFromLocation);
    onCleanup(() => {
      window.removeEventListener('popstate', syncCityContextFromLocation);
    });
  });

  const handleCityContextChange = (nextCitySlug: string | null): void => {
    if (cityContextSlug() === nextCitySlug) return;
    setCityContextSlug(nextCitySlug);
    if (!isBrowser) return;

    const targetPath = buildCityPath(nextCitySlug);
    if (normalizePathname(window.location.pathname) === normalizePathname(targetPath)) return;
    history.pushState(buildCityNavigationHistoryState(history.state), '', targetPath);
  };

  return {
    cityContextSlug,
    setCityContextSlug,
    handleCityContextChange,
  };
}
