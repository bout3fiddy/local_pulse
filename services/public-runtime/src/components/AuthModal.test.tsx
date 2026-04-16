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

vi.mock('@/design-system/primitives/ModalShell', () => ({
  default: (props: { children: JSX.Element }) => <div>{props.children}</div>,
}));

describe('AuthModal', () => {
  it('uses AuthPanel', () => {
    render(() => <AuthModal open={true} onOpenChange={() => undefined} />);

    expect(screen.getByTestId('auth-panel')).toBeInTheDocument();
    expect(authPanelMock).toHaveBeenCalled();
  });
});
