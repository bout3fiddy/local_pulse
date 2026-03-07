import { createRoot } from 'solid-js';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useLandingCityContext } from './useLandingCityContext';

vi.mock('@/utils/cityContext', () => ({
  getCitySlugFromPath: (pathname: string) => {
    const match = pathname.match(/^\/cities\/([^/]+)/);
    return match ? match[1] : null;
  },
  buildCityPath: (slug: string | null) => (slug ? `/cities/${slug}/` : '/'),
}));

describe('useLandingCityContext', () => {
  beforeEach(() => {
    history.replaceState({}, '', '/');
  });

  afterEach(() => {
    history.replaceState({}, '', '/');
  });

  it('returns null city slug on root path', () => {
    createRoot((dispose) => {
      const { cityContextSlug } = useLandingCityContext(true);
      expect(cityContextSlug()).toBeNull();
      dispose();
    });
  });

  it('reads city slug from current pathname', () => {
    history.replaceState({}, '', '/cities/amsterdam/');

    createRoot((dispose) => {
      const { cityContextSlug } = useLandingCityContext(true);
      expect(cityContextSlug()).toBe('amsterdam');
      dispose();
    });
  });

  it('does not read window location when not in browser', () => {
    history.replaceState({}, '', '/cities/amsterdam/');

    createRoot((dispose) => {
      const { cityContextSlug } = useLandingCityContext(false);
      expect(cityContextSlug()).toBeNull();
      dispose();
    });
  });

  it('updates city slug via setCityContextSlug', () => {
    createRoot((dispose) => {
      const { cityContextSlug, setCityContextSlug } = useLandingCityContext(true);
      setCityContextSlug('berlin');
      expect(cityContextSlug()).toBe('berlin');
      dispose();
    });
  });

  it('pushes history state when city context changes', () => {
    createRoot((dispose) => {
      const { handleCityContextChange } = useLandingCityContext(true);

      handleCityContextChange('amsterdam');

      expect(window.location.pathname).toBe('/cities/amsterdam/');
      dispose();
    });
  });

  it('navigates to root when city context is cleared', () => {
    history.replaceState({}, '', '/cities/amsterdam/');

    createRoot((dispose) => {
      const { handleCityContextChange } = useLandingCityContext(true);

      handleCityContextChange(null);

      expect(window.location.pathname).toBe('/');
      dispose();
    });
  });

  it('does not push duplicate history entry for same city', () => {
    createRoot((dispose) => {
      const { handleCityContextChange } = useLandingCityContext(true);

      handleCityContextChange('amsterdam');
      const lengthAfterFirst = history.length;

      handleCityContextChange('amsterdam');
      expect(history.length).toBe(lengthAfterFirst);
      dispose();
    });
  });

  it('strips lpEvent from history state during city navigation', () => {
    history.replaceState({ lpEvent: true, keepMe: 'yes' }, '', '/cities/amsterdam/');

    createRoot((dispose) => {
      const { handleCityContextChange } = useLandingCityContext(true);

      handleCityContextChange(null);

      const state = history.state as Record<string, unknown> | null;
      expect(state?.keepMe).toBe('yes');
      expect(state?.lpEvent).toBeUndefined();
      dispose();
    });
  });

  it('sets history state to null when no non-lpEvent keys remain', () => {
    history.replaceState({ lpEvent: true }, '', '/cities/amsterdam/');

    createRoot((dispose) => {
      const { handleCityContextChange } = useLandingCityContext(true);

      handleCityContextChange(null);

      expect(history.state).toBeNull();
      dispose();
    });
  });

  it('does not modify history when not in browser', () => {
    createRoot((dispose) => {
      const { handleCityContextChange, cityContextSlug } = useLandingCityContext(false);

      handleCityContextChange('berlin');

      // Signal updates even when not in browser
      expect(cityContextSlug()).toBe('berlin');
      // But location is unchanged (no pushState called)
      expect(window.location.pathname).toBe('/');
      dispose();
    });
  });
});
