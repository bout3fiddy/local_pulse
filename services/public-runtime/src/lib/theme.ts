import { createSignal } from 'solid-js';

export type Theme = 'dark' | 'light';

export const THEME_STORAGE_KEY = 'lp-theme';

export const THEME_META_COLOR: Record<Theme, string> = {
  dark: '#121210',
  light: '#f6f6f3',
};

function readStoredTheme(): Theme {
  if (typeof window === 'undefined') return 'dark';
  try {
    return window.localStorage.getItem(THEME_STORAGE_KEY) === 'light' ? 'light' : 'dark';
  } catch {
    return 'dark';
  }
}

function readInitialTheme(): Theme {
  if (typeof document !== 'undefined') {
    const attr = document.documentElement.dataset.theme;
    if (attr === 'light' || attr === 'dark') {
      return attr;
    }
  }
  return readStoredTheme();
}

function applyThemeToDocument(next: Theme): void {
  if (typeof document === 'undefined') return;
  document.documentElement.dataset.theme = next;
  const meta = document.querySelector<HTMLMetaElement>('meta[name="theme-color"]');
  if (meta) {
    meta.setAttribute('content', THEME_META_COLOR[next]);
  }
}

const [themeSignal, setThemeSignal] = createSignal<Theme>(readInitialTheme());

export const theme = themeSignal;

export function setTheme(next: Theme): void {
  // Document first, so effects on `theme` that read computed styles see the new tokens.
  applyThemeToDocument(next);
  setThemeSignal(next);
  if (typeof window !== 'undefined') {
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, next);
    } catch {
      // Storage may be unavailable in private browsing or restricted contexts.
    }
  }
}

export function toggleTheme(): void {
  setTheme(themeSignal() === 'dark' ? 'light' : 'dark');
}

export function initTheme(): Theme {
  const initial = readStoredTheme();
  setThemeSignal(initial);
  applyThemeToDocument(initial);
  return initial;
}
