import '@testing-library/jest-dom/vitest';

/**
 * Global test setup for Vitest + Solid.js Testing Library
 */

// Mock fetch globally
globalThis.fetch = vi.fn();

// Clean up after each test
afterEach(() => {
  vi.clearAllMocks();
});
