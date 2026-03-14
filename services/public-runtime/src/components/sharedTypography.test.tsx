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
vi.mock('@/components/ui/ModalShell', () => ({
  default: (props: { children: JSX.Element }) => <div data-testid="modal-shell">{props.children}</div>,
}));

vi.mock('@/components/ui/modalPrimitives', () => ({
  buildModalSurfaceClass: () => 'mock-surface',
}));

// ---------------------------------------------------------------------------
// AuthModal
// ---------------------------------------------------------------------------
vi.mock('@/components/AuthPanel', () => ({
  default: () => <div data-testid="auth-panel" />,
}));

describe('AuthModal — semantic class composition', () => {
  it('renders modal-section-title on the heading', async () => {
    const AuthModal = (await import('./AuthModal')).default;
    render(() => <AuthModal open={true} onOpenChange={() => undefined} />);

    const heading = screen.getByText('Sign in');
    expect(heading.className).toContain('modal-section-title');
    expect(heading.className).not.toContain('font-mono');
  });

  it('renders modal-subtitle on description paragraph', async () => {
    const AuthModal = (await import('./AuthModal')).default;
    render(() => (
      <AuthModal open={true} onOpenChange={() => undefined} description="Welcome back" />
    ));

    const subtitle = screen.getByText('Welcome back');
    expect(subtitle.className).toContain('modal-subtitle');
    expect(subtitle.className).not.toContain('px-5');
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
