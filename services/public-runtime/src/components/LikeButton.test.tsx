import { render, screen, fireEvent, waitFor } from '@solidjs/testing-library';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { createSignal } from 'solid-js';
import LikeButton from './LikeButton';
import { clearLikeStates } from '@/stores/likes';

const mockFetch = vi.mocked(fetch);

const [authSignal, setAuthSignal] = createSignal(true);
const [tokenSignal, setTokenSignal] = createSignal<string | null>('token-123');
const [userSignal, setUserSignal] = createSignal<object | null>({ id: 'user-1' });

vi.mock('@/stores/auth', () => {
  return {
    useAuth: () => ({
      isAuthenticated: () => authSignal(),
      user: () => userSignal(),
      error: () => null,
      loading: () => false,
    }),
    getAccessToken: () => tokenSignal(),
    isAuthBypassed: () => false,
  };
});

vi.mock('@/lib/telemetry', () => ({
  submitLikeTelemetry: vi.fn(),
}));

const mockDispatchPosterLiked = vi.fn();
const mockDispatchPosterUnliked = vi.fn();

vi.mock('@/utils/posterEvents', () => ({
  dispatchPosterLiked: (posterId: string) => mockDispatchPosterLiked(posterId),
  dispatchPosterUnliked: (posterId: string) => mockDispatchPosterUnliked(posterId),
}));

vi.mock('@/components/AuthModal', () => ({
  default: () => null,
}));

describe('LikeButton', () => {
  beforeEach(() => {
    mockFetch.mockReset();
    mockDispatchPosterLiked.mockReset();
    mockDispatchPosterUnliked.mockReset();
    clearLikeStates();
    setAuthSignal(true);
    setTokenSignal('token-123');
    setUserSignal({ id: 'user-1' });
  });

  it('fetches initial like state on mount', async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      headers: new Headers({ 'content-type': 'application/json' }),
      json: () => Promise.resolve({ liked: true, count: 3 }),
    } as Response);

    render(() => <LikeButton posterId="poster-1" />);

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

    render(() => <LikeButton posterId="poster-2" />);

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

  it('does not post likes for unauthenticated users', async () => {
    setAuthSignal(false);
    setTokenSignal(null);
    setUserSignal(null);

    mockFetch.mockResolvedValueOnce({
      ok: true,
      headers: new Headers({ 'content-type': 'application/json' }),
      json: () => Promise.resolve({ liked: false, count: 0 }),
    } as Response);

    render(() => <LikeButton posterId="poster-3" />);

    const button = await screen.findByRole('button', { name: /like event/i });
    // Button is enabled but clicking shows auth modal instead of posting
    expect(button).not.toBeDisabled();

    fireEvent.click(button);

    // Only the initial GET request should be made, no POST
    await waitFor(() => {
      expect(mockFetch).toHaveBeenCalledTimes(1);
    });
  });

  it('refetches like state when auth token becomes available', async () => {
    setAuthSignal(false);
    setTokenSignal(null);
    setUserSignal(null);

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

    render(() => <LikeButton posterId="poster-4" />);

    await waitFor(() => {
      expect(mockFetch).toHaveBeenCalledWith(
        '/api/events/poster-4/like',
        expect.objectContaining({ method: 'GET' })
      );
    });

    setTokenSignal('token-456');
    setAuthSignal(true);
    setUserSignal({ id: 'user-1' });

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

  it('dispatches posterLiked event when liking a poster', async () => {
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

    render(() => <LikeButton posterId="poster-like-test" />);

    const button = await screen.findByRole('button', { name: /like event/i });
    fireEvent.click(button);

    await waitFor(() => {
      expect(mockDispatchPosterLiked).toHaveBeenCalledWith('poster-like-test');
    });
    expect(mockDispatchPosterUnliked).not.toHaveBeenCalled();
  });

  it('dispatches posterUnliked event when unliking a poster', async () => {
    mockFetch
      .mockResolvedValueOnce({
        ok: true,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: () => Promise.resolve({ liked: true, count: 1 }),
      } as Response)
      .mockResolvedValueOnce({
        ok: true,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: () => Promise.resolve({ liked: false, count: 0 }),
      } as Response);

    render(() => <LikeButton posterId="poster-unlike-test" />);

    const button = await screen.findByRole('button', { name: /unlike event/i });
    fireEvent.click(button);

    await waitFor(() => {
      expect(mockDispatchPosterUnliked).toHaveBeenCalledWith('poster-unlike-test');
    });
    expect(mockDispatchPosterLiked).not.toHaveBeenCalled();
  });
});
