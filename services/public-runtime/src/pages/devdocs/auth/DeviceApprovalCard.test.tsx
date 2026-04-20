/**
 * DeviceApprovalCard — `?user_code=…` approval surface on `/dev`.
 *
 * Mocks the auth store + API client so the component test runs against
 * pure UI state without touching Hanko, the SPA's auth bootstrap, or
 * the network. The router is wired with `MemoryRouter` so query params
 * flow through `useSearchParams()` exactly the way they do in the SPA.
 */

import { fireEvent, render, screen, waitFor } from '@solidjs/testing-library';
import { createMemoryHistory, MemoryRouter, Route } from '@solidjs/router';
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest';

import { DEVICE_CODE_PATHS } from '@localpulse/api-contracts';

const ACCESS_TOKEN = 'jwt-token-from-hanko';

let isAuthValue = false;

vi.mock('@/stores/auth', () => ({
  useAuth: () => ({
    session: () => ({ access_token: ACCESS_TOKEN, expires_at: Date.now() + 60_000 }),
    isAuthenticated: () => isAuthValue,
    authEvent: () => null,
  }),
}));

// Stub AuthPanel so the component test doesn't pull in the
// `<hanko-auth />` web component + Hanko SDK bootstrap.
vi.mock('@/components/AuthPanel', () => ({
  default: () => <div data-testid="auth-panel-stub" />,
}));

let approveImpl: (userCode: string, accessToken: string) => Promise<unknown> = async () => ({
  ok: true,
  user_code: 'ABCD2345',
});

vi.mock('@/lib/api/deviceAuth', () => ({
  approveDeviceCode: (userCode: string, accessToken: string) =>
    approveImpl(userCode, accessToken),
}));

import { ApiError } from '@/lib/api/client';
import { DeviceApprovalCard } from './DeviceApprovalCard';

beforeEach(() => {
  isAuthValue = false;
  approveImpl = async () => ({ ok: true, user_code: 'ABCD2345' });
});

afterEach(() => {
  vi.clearAllMocks();
});

function renderAt(path: string) {
  const history = createMemoryHistory();
  history.set({ value: path });
  return render(() => (
    <MemoryRouter history={history}>
      <Route path="*" component={() => <DeviceApprovalCard />} />
    </MemoryRouter>
  ));
}

describe('DeviceApprovalCard', () => {
  test('renders nothing when ?user_code is absent', () => {
    const { container } = renderAt('/dev');
    expect(container.querySelector('[data-testid="device-approval-card"]')).toBeNull();
  });

  test('renders nothing when the user_code is malformed (wrong length)', () => {
    const { container } = renderAt('/dev?user_code=ABC');
    expect(container.querySelector('[data-testid="device-approval-card"]')).toBeNull();
  });

  test('shows the formatted user_code in the flat pill when ?user_code is present', () => {
    renderAt('/dev?user_code=abcd2345');
    // Flat-pill layout — visible spaces around the dash so the two
    // 4-char halves read distinctly without separate slot boxes.
    expect(screen.getByTestId('device-approval-user-code').textContent).toBe(
      'ABCD - 2345',
    );
  });

  test('shows a sign-in CTA + swaps in the AuthPanel when not authenticated', () => {
    renderAt('/dev?user_code=ABCD2345');
    const button = screen.getByTestId('device-approval-signin');
    expect(button).toBeTruthy();
    // Approval body is visible, AuthPanel hasn't swapped in yet.
    expect(screen.queryByTestId('auth-panel-stub')).toBeNull();
    fireEvent.click(button);
    // Clicking the CTA swaps the modal content to the canonical Hanko
    // `<hanko-auth />` (stubbed here) rather than calling the no-op
    // adapter `signIn()` or opening a second modal on top.
    expect(screen.getByTestId('auth-panel-stub')).toBeTruthy();
  });

  test('shows an Approve button when authenticated, calls approveDeviceCode with the normalized code', async () => {
    isAuthValue = true;
    let approveArgs: { userCode: string; accessToken: string } | null = null;
    approveImpl = async (userCode, accessToken) => {
      approveArgs = { userCode, accessToken };
      return { ok: true, user_code: userCode };
    };
    renderAt('/dev?user_code=abcd-2345');
    const approveBtn = screen.getByTestId('device-approval-approve');
    fireEvent.click(approveBtn);
    await waitFor(() =>
      expect(screen.getByTestId('device-approval-success')).toBeTruthy(),
    );
    expect(approveArgs).toEqual({
      userCode: 'ABCD2345',
      accessToken: ACCESS_TOKEN,
    });
  });

  test('success message remains visible after the URL param is cleared', async () => {
    isAuthValue = true;
    approveImpl = async (userCode) => ({ ok: true, user_code: userCode });
    renderAt('/dev?user_code=ABCD2345');
    fireEvent.click(screen.getByTestId('device-approval-approve'));
    // The approved state setter + the setSearchParams({ user_code: undefined })
    // run back-to-back; if the outer `Show` only gated on userCode, the
    // success message would unmount in the same tick.
    await waitFor(() =>
      expect(screen.getByTestId('device-approval-success')).toBeTruthy(),
    );
    expect(screen.getByTestId('device-approval-success').textContent).toContain(
      'Approved',
    );
    // And the underlying code display is gone (replaced by the success card).
    expect(screen.queryByTestId('device-approval-user-code')).toBeNull();
  });

  test('renders an inline error on 404 (expired/already-approved)', async () => {
    isAuthValue = true;
    approveImpl = async () => {
      throw new ApiError('not found', 404);
    };
    renderAt('/dev?user_code=ABCD2345');
    fireEvent.click(screen.getByTestId('device-approval-approve'));
    await waitFor(() =>
      expect(screen.getByTestId('device-approval-error')).toBeTruthy(),
    );
    expect(screen.getByTestId('device-approval-error').textContent).toContain(
      'no longer pending',
    );
  });

  test('approval URL constant matches the api-contracts wire path', () => {
    // Structural pin — if DEVICE_CODE_PATHS.APPROVE drifts, callers update
    // automatically; this test documents the wire constant the SPA relies on.
    expect(DEVICE_CODE_PATHS.APPROVE).toBe('/api/auth/device/approve');
  });
});
