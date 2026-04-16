/**
 * Tests that shared typography semantic CSS classes are correctly applied
 * after extracting repeated Tailwind strings into design-system classes.
 *
 * These tests verify the class composition refactoring produces the expected
 * class attributes without changing rendered behavior.
 */
import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import type { JSX } from 'solid-js';

// ---------------------------------------------------------------------------
// Shared mocks
// ---------------------------------------------------------------------------
vi.mock('@/design-system/primitives/ModalShell', () => ({
  default: (props: { children: JSX.Element }) => <div data-testid="modal-shell">{props.children}</div>,
}));

vi.mock('@/design-system/primitives/modalPrimitives', () => ({
  buildModalSurfaceClass: () => 'mock-surface',
}));

// ---------------------------------------------------------------------------
// AuthModal
// ---------------------------------------------------------------------------
vi.mock('@/components/AuthPanel', () => ({
  default: () => <div data-testid="auth-panel" />,
}));

describe('AuthModal — semantic class composition', () => {
  it('has no heading — the SIGN IN button is self-explanatory', async () => {
    const AuthModal = (await import('./AuthModal')).default;
    render(() => <AuthModal open={true} onOpenChange={() => undefined} />);

    expect(screen.queryByRole('heading')).not.toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// Input — field-error-hint
// ---------------------------------------------------------------------------
describe('Input — field-error-hint class', () => {
  it('renders field-error-hint on error text', async () => {
    const Input = (await import('./ui/Input')).default;
    render(() => <Input error="Required field" value="" />);

    const errorEl = screen.getByText('Required field');
    expect(errorEl.className).toContain('field-error-hint');
    expect(errorEl.className).not.toContain('text-accent-red');
  });
});
