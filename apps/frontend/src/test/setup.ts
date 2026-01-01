import '@testing-library/jest-dom/vitest';
import { vi } from 'vitest';

/**
 * Global test setup for Vitest + Solid.js Testing Library
 */

// Mock fetch globally
globalThis.fetch = vi.fn();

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
