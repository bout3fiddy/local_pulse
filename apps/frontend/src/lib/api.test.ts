import { describe, it, expect, vi, beforeEach } from 'vitest';
import { api, ApiError } from '@/lib/api';

describe('api', () => {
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
        '/api/events/1',
        expect.objectContaining({
          method: 'GET',
          headers: expect.objectContaining({
            'Accept': 'application/json',
          }),
        })
      );
      expect(result).toEqual(mockData);
    });

    it('dedupes concurrent GET requests', async () => {
      let resolveFetch: (value: Response) => void = () => undefined;
      const pending = new Promise<Response>((resolve) => {
        resolveFetch = resolve;
      });

      vi.mocked(fetch).mockReturnValueOnce(pending);

      const firstRequest = api.get('/events');
      const secondRequest = api.get('/events');

      expect(fetch).toHaveBeenCalledTimes(1);

      resolveFetch({
        ok: true,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: () => Promise.resolve([]),
      } as Response);

      await expect(firstRequest).resolves.toEqual([]);
      await expect(secondRequest).resolves.toEqual([]);
    });

    it('throws error with status on non-2xx response', async () => {
      vi.mocked(fetch).mockResolvedValueOnce({
        ok: false,
        status: 404,
        statusText: 'Not Found',
        headers: new Headers({ 'content-type': 'application/json' }),
        text: () => Promise.resolve(JSON.stringify({ detail: 'Not found' })),
      } as Response);

      const request = api.get('/events/999');

      await expect(request).rejects.toBeInstanceOf(ApiError);
      await expect(request).rejects.toMatchObject({
        status: 404,
        body: { detail: 'Not found' },
      });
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

  describe('upload', () => {
    it('uploads form data without overriding content-type', async () => {
      const formData = new FormData();
      formData.append('file', new Blob(['x'], { type: 'text/plain' }), 'test.txt');

      vi.mocked(fetch).mockResolvedValueOnce({
        ok: true,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: () => Promise.resolve({ status: 'ok' }),
      } as Response);

      await api.upload('/upload', formData);

      expect(fetch).toHaveBeenCalledWith(
        '/api/upload',
        expect.objectContaining({
          method: 'POST',
          body: formData,
        })
      );

      const [, options] = vi.mocked(fetch).mock.calls[0];
      const headers = (options as RequestInit).headers as Record<string, string>;
      expect(headers?.['Content-Type']).toBeUndefined();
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
        text: () => Promise.resolve(''),
      } as Response);

      const result = await api.get('/health');
      expect(result).toEqual({});
    });

    it('handles 204 No Content responses', async () => {
      vi.mocked(fetch).mockResolvedValueOnce({
        ok: true,
        status: 204,
        headers: new Headers({}),
        text: () => Promise.resolve(''),
      } as Response);

      const result = await api.delete('/events/1');
      expect(result).toBeUndefined();
    });
  });
});
