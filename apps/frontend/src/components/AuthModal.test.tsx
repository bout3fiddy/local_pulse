import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import type { JSX } from 'solid-js';
import AuthModal from './AuthModal';

const authPanelMock = vi.fn();

vi.mock('@/components/AuthPanel', () => ({
  default: (props: { variant?: string }) => {
    authPanelMock(props);
    return <div data-testid="auth-panel" />;
  },
}));

vi.mock('@/components/ui/ModalShell', () => ({
  default: (props: { children: JSX.Element }) => <div>{props.children}</div>,
}));

describe('AuthModal', () => {
  it('uses AuthPanel and forwards variant', () => {
    render(() => <AuthModal open={true} onOpenChange={() => undefined} variant="compact" />);

    expect(screen.getByTestId('auth-panel')).toBeInTheDocument();
    expect(authPanelMock).toHaveBeenCalledWith(expect.objectContaining({ variant: 'compact' }));
  });
});
