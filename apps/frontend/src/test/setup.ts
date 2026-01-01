import '@testing-library/jest-dom/vitest';
import { vi } from 'vitest';

/**
 * Global test setup for Vitest + Solid.js Testing Library
 */

// Mock fetch globally
globalThis.fetch = vi.fn();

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

vi.mock('@/components/ui', () => ({
  Badge: MockBadge,
  Spinner: MockSpinner,
}));

// Clean up after each test
afterEach(() => {
  vi.clearAllMocks();
});
