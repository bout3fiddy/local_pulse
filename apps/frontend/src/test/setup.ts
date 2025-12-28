import '@testing-library/jest-dom/vitest';

/**
 * Global test setup for Vitest + Solid.js Testing Library
 */

// Mock fetch globally
global.fetch = vi.fn();

// Clean up after each test
afterEach(() => {
  vi.clearAllMocks();
});
