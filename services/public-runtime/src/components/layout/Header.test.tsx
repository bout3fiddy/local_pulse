import { readFileSync } from 'node:fs';
import type { JSX } from 'solid-js';
import { fireEvent, render, screen } from '@solidjs/testing-library';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import Header from './Header';

const authState = vi.hoisted(() => ({
  user: { id: 'user-1', email: 'user@example.com' } as { id: string; email: string } | null,
  profile: { display_name: 'User', avatar_url: null, cities: [] as string[] } as {
    display_name: string;
    avatar_url: string | null;
    cities: string[];
  } | null,
  loading: false,
  initialized: true,
  isAuthenticated: true,
}));

const mobileState = vi.hoisted(() => ({ value: false }));
const draftsState = vi.hoisted(() => ({
  hasReadyDrafts: false,
  readyCount: 0,
  processingCount: 0,
}));
const signOutMock = vi.hoisted(() => vi.fn());
const setAuthIntentMock = vi.hoisted(() => vi.fn());
const clearAuthIntentMock = vi.hoisted(() => vi.fn());
const navigateMock = vi.hoisted(() => vi.fn());

vi.mock('@/stores/auth', () => ({
  useAuth: () => ({
    user: () => authState.user,
    profile: () => authState.profile,
    loading: () => authState.loading,
    initialized: () => authState.initialized,
    isAuthenticated: () => authState.isAuthenticated,
  }),
  signOut: () => signOutMock(),
  isAuthBypassed: () => false,
}));

vi.mock('@/hooks/useMobile', () => ({
  useMobile: () => () => mobileState.value,
}));

vi.mock('@/hooks/useReadyDrafts', () => ({
  useReadyDrafts: () => ({
    hasReadyDrafts: () => draftsState.hasReadyDrafts,
    readyCount: () => draftsState.readyCount,
    processingCount: () => draftsState.processingCount,
  }),
}));

vi.mock('@/components/AuthModal', () => ({
  default: (props: { open: boolean; titleSuffix?: string }) => (
    <div
      data-testid="auth-modal"
      data-open={props.open ? 'true' : 'false'}
      data-title-suffix={props.titleSuffix ?? ''}
    />
  ),
}));

vi.mock('@/components/AuthPopover', () => ({
  default: (props: { trigger: JSX.Element; onOpenChange?: (open: boolean) => void }) => (
    <div data-testid="auth-popover">
      <button type="button" onClick={() => props.onOpenChange?.(true)}>
        Open Popover
      </button>
      <button type="button" onClick={() => props.onOpenChange?.(false)}>
        Close Popover
      </button>
      {props.trigger}
    </div>
  ),
}));

vi.mock('@/components/OnboardingModal', () => ({
  default: () => <div data-testid="onboarding-modal" />,
}));

vi.mock('@/components/ProfileMenu', () => ({
  default: (props: { displayName: string; email?: string }) => (
    <div data-testid="profile-menu">{props.displayName}</div>
  ),
}));

vi.mock('@/utils/authIntent', () => ({
  setAuthIntent: () => setAuthIntentMock(),
  clearAuthIntent: () => clearAuthIntentMock(),
}));

vi.mock('@solidjs/router', () => ({
  A: (props: { href: string; children: JSX.Element }) => (
    <a href={props.href}>{props.children}</a>
  ),
  useNavigate: () => navigateMock,
}));

describe('Header', () => {
  beforeEach(() => {
    authState.user = { id: 'user-1', email: 'user@example.com' };
    authState.profile = { display_name: 'User', avatar_url: null, cities: [] };
    authState.loading = false;
    authState.initialized = true;
    authState.isAuthenticated = true;
    mobileState.value = false;
    draftsState.hasReadyDrafts = false;
    draftsState.readyCount = 0;
    draftsState.processingCount = 0;
    signOutMock.mockClear();
    setAuthIntentMock.mockClear();
    clearAuthIntentMock.mockClear();
    navigateMock.mockClear();
  });

  it('renders publish CTA and profile menu', () => {
    const onPublish = vi.fn();
    render(() => <Header onPublish={onPublish} />);

    fireEvent.click(screen.getByRole('button', { name: /publish/i }));

    expect(onPublish).toHaveBeenCalled();
    expect(screen.getByTestId('profile-menu')).toBeInTheDocument();
  });

  it('falls back to landing upload intent when publish is clicked without onPublish', () => {
    render(() => <Header />);

    fireEvent.click(screen.getByRole('button', { name: /publish/i }));

    expect(navigateMock).toHaveBeenCalledWith('/publish');
  });

  it('shows review drafts CTA when ready drafts exist', () => {
    draftsState.hasReadyDrafts = true;
    draftsState.readyCount = 2;

    render(() => <Header />);

    const button = screen.getByRole('button', { name: /review drafts/i });
    expect(button.className).toContain('header-publish-btn--review');
  });

  it('shows processing badge when drafts are processing', () => {
    draftsState.hasReadyDrafts = false;
    draftsState.processingCount = 1;

    render(() => <Header />);

    expect(screen.getByText(/processing/i)).toBeInTheDocument();
  });

  it('loads header selectors from the dedicated stylesheet partial', () => {
    const entryCss = readFileSync(`${process.cwd()}/src/styles/index.css`, 'utf8');
    const headerCss = readFileSync(
      `${process.cwd()}/../../libs/web/design-system/styles/components/_site-header.css`,
      'utf8'
    );

    expect(entryCss).toMatch(
      /@import\s+['"]\.\.\/\.\.\/\.\.\/\.\.\/libs\/web\/design-system\/styles\/components\/_site-header\.css['"];/,
    );
    expect(headerCss).toMatch(/\.site-header\s*{/);
    expect(headerCss).toMatch(/\.header-publish-btn--processing::after\s*{/);
  });

  it('uses auth popovers on desktop when unauthenticated', () => {
    authState.user = null;
    authState.profile = null;
    authState.isAuthenticated = false;
    mobileState.value = false;

    render(() => <Header />);

    expect(screen.getAllByTestId('auth-popover')).toHaveLength(2);

    fireEvent.click(screen.getAllByText('Open Popover')[0]!);
    fireEvent.click(screen.getAllByText('Close Popover')[0]!);

    expect(setAuthIntentMock).toHaveBeenCalled();
    expect(clearAuthIntentMock).toHaveBeenCalled();
  });

  it('sets data-mobile-open on header when mobile menu is expanded (Firefox :has() fallback)', () => {
    mobileState.value = true;

    render(() => <Header />);

    const header = document.querySelector('.site-header') as HTMLElement;
    expect(header).toBeInTheDocument();
    expect(header.dataset.mobileOpen).toBeUndefined();

    fireEvent.click(screen.getByRole('button', { name: /menu/i }));
    expect(header.dataset.mobileOpen).toBe('');

    fireEvent.click(screen.getByRole('button', { name: /menu/i }));
    expect(header.dataset.mobileOpen).toBeUndefined();
  });

  it('opens auth modals on mobile for publish and sign-in', () => {
    authState.user = null;
    authState.profile = null;
    authState.isAuthenticated = false;
    mobileState.value = true;

    render(() => <Header />);

    // Multiple buttons in mobile view (header actions + mobile menu);
    // target the primary header buttons by class.
    const signInButtons = screen.getAllByRole('button', { name: /sign in/i });
    const headerSignIn = signInButtons.find((btn) => btn.classList.contains('header-cta'))!;
    fireEvent.click(headerSignIn);
    const authModals = screen.getAllByTestId('auth-modal');
    const signInModal = authModals.find(
      (modal) => modal.getAttribute('data-title-suffix') === ''
    );
    expect(signInModal?.getAttribute('data-open')).toBe('true');

    const publishButtons = screen.getAllByRole('button', { name: /publish/i });
    const headerPublish = publishButtons.find((btn) => btn.classList.contains('header-publish-btn'))!;
    fireEvent.click(headerPublish);
    const publishModal = authModals.find(
      (modal) => modal.getAttribute('data-title-suffix') === 'to publish your event'
    );
    expect(publishModal?.getAttribute('data-open')).toBe('true');
  });

});
