import { render, screen, fireEvent, waitFor } from '@solidjs/testing-library';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { createSignal } from 'solid-js';
import LikeButton from './LikeButton';

const mockFetch = vi.mocked(fetch);

let authValue = true;
let tokenValue: string | null = 'token-123';

vi.mock('@/stores/auth', () => {
  const [isAuthenticated] = createSignal(true);
  return {
    useAuth: () => ({
      isAuthenticated: () => authValue,
    }),
    getAccessToken: () => tokenValue,
  };
});

describe('LikeButton', () => {
  beforeEach(() => {
    mockFetch.mockReset();
    authValue = true;
    tokenValue = 'token-123';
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
    authValue = false;
    tokenValue = null;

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
});
