import '@testing-library/jest-dom/vitest';
import { vi } from 'vitest';

/**
 * Global test setup for Vitest + Solid.js Testing Library
 */

// Mock fetch globally
globalThis.fetch = vi.fn();

// Mock localStorage for jsdom environment
const localStorageMock = (() => {
  let store: Record<string, string> = {};
  return {
    getItem: (key: string) => store[key] ?? null,
    setItem: (key: string, value: string) => {
      store[key] = value;
    },
    removeItem: (key: string) => {
      delete store[key];
    },
    clear: () => {
      store = {};
    },
    get length() {
      return Object.keys(store).length;
    },
    key: (index: number) => Object.keys(store)[index] ?? null,
  };
})();

Object.defineProperty(globalThis, 'localStorage', {
  value: localStorageMock,
  writable: true,
});

globalThis.scrollTo = vi.fn();

// Mock URL APIs that jsdom doesn't implement
if (typeof URL.createObjectURL !== 'function') {
  URL.createObjectURL = vi.fn(() => 'blob:mock-url');
}
if (typeof URL.revokeObjectURL !== 'function') {
  URL.revokeObjectURL = vi.fn();
}

// Simplified UI component mocks to avoid client-only APIs in SSR
const MockBadge = (props: { children?: unknown }) => props.children;
const MockSpinner = () => null;

vi.mock('@/components/ui', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/components/ui')>();
  return {
    ...actual,
    Badge: MockBadge,
    Spinner: MockSpinner,
  };
});

// Clean up after each test
afterEach(() => {
  vi.clearAllMocks();
});
