import { describe, it, expect, vi, beforeEach } from 'vitest';
import { api } from './api';

describe('api', () => {
  const BASE_URL = 'http://localhost:3000';
  
  beforeEach(() => {
    vi.resetAllMocks();
  });

  describe('get', () => {
    it('makes GET request and returns JSON', async () => {
      const mockData = { id: 1, name: 'Test Event' };
      
      vi.mocked(fetch).mockResolvedValueOnce({
        ok: true,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: () => Promise.resolve(mockData),
      } as Response);

      const result = await api.get('/events/1');

      expect(fetch).toHaveBeenCalledWith(
        `${BASE_URL}/api/events/1`,
        expect.objectContaining({
          method: 'GET',
          headers: expect.objectContaining({
            'Accept': 'application/json',
          }),
        })
      );
      expect(result).toEqual(mockData);
    });

    it('throws error with status on non-2xx response', async () => {
      const errorBody = { detail: 'Not found' };
      
      vi.mocked(fetch).mockResolvedValueOnce({
        ok: false,
        status: 404,
        statusText: 'Not Found',
        json: () => Promise.resolve(errorBody),
      } as Response);

      let caughtError: Error | undefined;
      try {
        await api.get('/events/999');
      } catch (error) {
        caughtError = error as Error;
      }

      expect(caughtError).toBeDefined();
      expect(caughtError?.message).toContain('Not found');
      expect((caughtError as { status?: number })?.status).toBe(404);
    });

    it('appends query params to URL', async () => {
      vi.mocked(fetch).mockResolvedValueOnce({
        ok: true,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: () => Promise.resolve([]),
      } as Response);

      await api.get('/events', { params: { city: 'amsterdam', limit: '10' } });

      expect(fetch).toHaveBeenCalledWith(
        expect.stringContaining('city=amsterdam'),
        expect.anything()
      );
      expect(fetch).toHaveBeenCalledWith(
        expect.stringContaining('limit=10'),
        expect.anything()
      );
    });
  });

  describe('post', () => {
    it('makes POST request with JSON body', async () => {
      const requestBody = { title: 'New Event' };
      const responseData = { id: 1, ...requestBody };
      
      vi.mocked(fetch).mockResolvedValueOnce({
        ok: true,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: () => Promise.resolve(responseData),
      } as Response);

      const result = await api.post('/events', requestBody);

      expect(fetch).toHaveBeenCalledWith(
        '/api/events',
        expect.objectContaining({
          method: 'POST',
          headers: expect.objectContaining({
            'Accept': 'application/json',
            'Content-Type': 'application/json',
          }),
          body: JSON.stringify(requestBody),
        })
      );
      expect(result).toEqual(responseData);
    });
  });

  describe('patch', () => {
    it('makes PATCH request with partial body', async () => {
      const patchBody = { title: 'Updated Title' };
      const responseData = { id: 1, ...patchBody };
      
      vi.mocked(fetch).mockResolvedValueOnce({
        ok: true,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: () => Promise.resolve(responseData),
      } as Response);

      const result = await api.patch('/events/1', patchBody);

      expect(fetch).toHaveBeenCalledWith(
        '/api/events/1',
        expect.objectContaining({
          method: 'PATCH',
          body: JSON.stringify(patchBody),
        })
      );
      expect(result).toEqual(responseData);
    });
  });

  describe('delete', () => {
    it('makes DELETE request', async () => {
      vi.mocked(fetch).mockResolvedValueOnce({
        ok: true,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: () => Promise.resolve({}),
      } as Response);

      await api.delete('/events/1');

      expect(fetch).toHaveBeenCalledWith(
        '/api/events/1',
        expect.objectContaining({
          method: 'DELETE',
        })
      );
    });
  });

  describe('error handling', () => {
    it('handles network errors', async () => {
      vi.mocked(fetch).mockRejectedValueOnce(new Error('Network error'));

      await expect(api.get('/events')).rejects.toThrow();
    });

    it('handles empty responses', async () => {
      vi.mocked(fetch).mockResolvedValueOnce({
        ok: true,
        headers: new Headers({}),
        json: () => Promise.resolve({}),
      } as Response);

      const result = await api.get('/health');
      expect(result).toEqual({});
    });

    it('handles 204 No Content responses', async () => {
      vi.mocked(fetch).mockResolvedValueOnce({
        ok: true,
        status: 204,
        headers: new Headers({}),
      } as Response);

      const result = await api.delete('/events/1');
      expect(result).toBeUndefined();
    });
  });
});
