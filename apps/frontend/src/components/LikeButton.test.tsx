import { render, screen, fireEvent, waitFor } from '@solidjs/testing-library';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { createSignal } from 'solid-js';
import LikeButton from './LikeButton';

const mockFetch = vi.mocked(fetch);

const [authSignal, setAuthSignal] = createSignal(true);
const [tokenSignal, setTokenSignal] = createSignal<string | null>('token-123');

vi.mock('@/stores/auth', () => {
  return {
    useAuth: () => ({
      isAuthenticated: () => authSignal(),
    }),
    getAccessToken: () => tokenSignal(),
  };
});

vi.mock('@/lib/telemetry', () => ({
  submitLikeTelemetry: vi.fn(),
}));

describe('LikeButton', () => {
  beforeEach(() => {
    mockFetch.mockReset();
    setAuthSignal(true);
    setTokenSignal('token-123');
  });

  it('fetches initial like state on mount', async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      headers: new Headers({ 'content-type': 'application/json' }),
      json: () => Promise.resolve({ liked: true, count: 3 }),
    } as Response);

    render(() => <LikeButton eventId="poster-1" />);

    await waitFor(() => {
      expect(mockFetch).toHaveBeenCalledWith(
        '/api/events/poster-1/like',
        expect.objectContaining({ method: 'GET' })
      );
    });
  });

  it('toggles like state via POST when authenticated', async () => {
    mockFetch
      .mockResolvedValueOnce({
        ok: true,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: () => Promise.resolve({ liked: false, count: 0 }),
      } as Response)
      .mockResolvedValueOnce({
        ok: true,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: () => Promise.resolve({ liked: true, count: 1 }),
      } as Response);

    render(() => <LikeButton eventId="poster-2" />);

    const button = await screen.findByRole('button', { name: /like event/i });
    fireEvent.click(button);

    await waitFor(() => {
      expect(mockFetch).toHaveBeenCalledWith(
        '/api/events/poster-2/like',
        expect.objectContaining({
          method: 'POST',
          headers: expect.objectContaining({
            Authorization: 'Bearer token-123',
          }),
        })
      );
    });
  });

  it('disables for guests and does not post likes', async () => {
    setAuthSignal(false);
    setTokenSignal(null);

    mockFetch.mockResolvedValueOnce({
      ok: true,
      headers: new Headers({ 'content-type': 'application/json' }),
      json: () => Promise.resolve({ liked: false, count: 0 }),
    } as Response);

    render(() => <LikeButton eventId="poster-3" />);

    const button = await screen.findByRole('button', { name: /like event/i });
    expect(button).toBeDisabled();

    fireEvent.click(button);

    await waitFor(() => {
      expect(mockFetch).toHaveBeenCalledTimes(1);
    });
  });

  it('refetches like state when auth token becomes available', async () => {
    setAuthSignal(false);
    setTokenSignal(null);

    mockFetch
      .mockResolvedValueOnce({
        ok: true,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: () => Promise.resolve({ liked: false, count: 3 }),
      } as Response)
      .mockResolvedValueOnce({
        ok: true,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: () => Promise.resolve({ liked: true, count: 3 }),
      } as Response);

    render(() => <LikeButton eventId="poster-4" />);

    await waitFor(() => {
      expect(mockFetch).toHaveBeenCalledWith(
        '/api/events/poster-4/like',
        expect.objectContaining({ method: 'GET' })
      );
    });

    setTokenSignal('token-456');
    setAuthSignal(true);

    await waitFor(() => {
      expect(mockFetch).toHaveBeenCalledTimes(2);
    });

    expect(mockFetch).toHaveBeenLastCalledWith(
      '/api/events/poster-4/like',
      expect.objectContaining({
        method: 'GET',
        headers: expect.objectContaining({
          Authorization: 'Bearer token-456',
        }),
      })
    );
  });
});
