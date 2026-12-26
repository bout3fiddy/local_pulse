import { createRenderEffect, createRoot } from 'solid-js';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import {
  THEME_META_COLOR,
  THEME_STORAGE_KEY,
  initTheme,
  setTheme,
  theme,
  toggleTheme,
} from './theme';

describe('theme', () => {
  let metaTag: HTMLMetaElement;

  beforeEach(() => {
    window.localStorage.clear();
    delete document.documentElement.dataset.theme;
    metaTag = document.createElement('meta');
    metaTag.name = 'theme-color';
    metaTag.content = THEME_META_COLOR.dark;
    document.head.appendChild(metaTag);
  });

  afterEach(() => {
    metaTag.remove();
    window.localStorage.clear();
    delete document.documentElement.dataset.theme;
  });

  it('updates the document before notifying effects, so they can read the new tokens', () => {
    initTheme();
    const seen: string[] = [];
    const dispose = createRoot((stop) => {
      createRenderEffect(() => seen.push(`${theme()}:${document.documentElement.dataset.theme}`));
      return stop;
    });
    setTheme('light');
    dispose();
    expect(seen).toEqual(['dark:dark', 'light:light']);
  });

  it('defaults to Nocturnal Dark when no preference is stored', () => {
    const resolved = initTheme();
    expect(resolved).toBe('dark');
    expect(theme()).toBe('dark');
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(metaTag.getAttribute('content')).toBe(THEME_META_COLOR.dark);
  });

  it('restores light theme when lp-theme=light is stored', () => {
    window.localStorage.setItem(THEME_STORAGE_KEY, 'light');
    const resolved = initTheme();
    expect(resolved).toBe('light');
    expect(theme()).toBe('light');
    expect(document.documentElement.dataset.theme).toBe('light');
    expect(metaTag.getAttribute('content')).toBe(THEME_META_COLOR.light);
  });

  it('toggles between dark and light and persists preference', () => {
    initTheme();
    toggleTheme();
    expect(theme()).toBe('light');
    expect(document.documentElement.dataset.theme).toBe('light');
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('light');
    expect(metaTag.getAttribute('content')).toBe(THEME_META_COLOR.light);

    toggleTheme();
    expect(theme()).toBe('dark');
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('dark');
    expect(metaTag.getAttribute('content')).toBe(THEME_META_COLOR.dark);
  });

  it('supports explicit setTheme calls', () => {
    setTheme('light');
    expect(theme()).toBe('light');
    expect(document.documentElement.dataset.theme).toBe('light');
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('light');

    setTheme('dark');
    expect(theme()).toBe('dark');
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('dark');
  });
});
