import type { JSX } from 'solid-js';
import { fireEvent, render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import Header from './Header';

const authState = vi.hoisted(() => ({
  user: { id: 'user-1', email: 'user@example.com' },
  profile: { display_name: 'User', avatar_url: null, cities: [] as string[] },
  loading: false,
  initialized: true,
  isAuthenticated: true,
}));

vi.mock('@stores/auth', () => ({
  useAuth: () => ({
    user: () => authState.user,
    profile: () => authState.profile,
    loading: () => authState.loading,
    initialized: () => authState.initialized,
    isAuthenticated: () => authState.isAuthenticated,
  }),
  signOut: vi.fn(),
}));

vi.mock('@/hooks/useMobile', () => ({
  useMobile: () => () => false,
}));

vi.mock('@/hooks/useReadyDrafts', () => ({
  useReadyDrafts: () => ({
    hasReadyDrafts: () => false,
    readyCount: () => 0,
    processingCount: () => 0,
  }),
}));

vi.mock('@/components/AuthModal', () => ({
  default: () => <div data-testid="auth-modal" />,
}));

vi.mock('@/components/AuthPopover', () => ({
  default: (props: { trigger: JSX.Element }) => (
    <div data-testid="auth-popover">{props.trigger}</div>
  ),
}));

vi.mock('@/components/OnboardingModal', () => ({
  default: () => <div data-testid="onboarding-modal" />,
}));

vi.mock('@/components/ProfileMenu', () => ({
  default: (props: { displayName: string }) => (
    <div data-testid="profile-menu">{props.displayName}</div>
  ),
}));

vi.mock('@/utils/authIntent', () => ({
  setAuthIntent: vi.fn(),
  clearAuthIntent: vi.fn(),
}));

vi.mock('@solidjs/router', () => ({
  A: (props: { href: string; children: JSX.Element }) => (
    <a href={props.href}>{props.children}</a>
  ),
}));

describe('Header', () => {
  it('renders publish CTA and profile menu', () => {
    const onPublish = vi.fn();
    render(() => <Header onPublish={onPublish} />);

    fireEvent.click(screen.getByRole('button', { name: /publish/i }));

    expect(onPublish).toHaveBeenCalled();
    expect(screen.getByTestId('profile-menu')).toBeInTheDocument();
  });
});
