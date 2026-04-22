import { describe, expect, it } from 'vitest';
import {
  buildHeadersKey,
  buildRequestHeaders,
  buildRequestUrl,
  parseApiErrorBody,
  parseResponseBody,
} from './clientRequestUtils';

describe('clientRequestUtils', () => {
  describe('buildRequestUrl', () => {
    it('prefixes API base for relative endpoints and appends params', () => {
      const url = buildRequestUrl('/events', { city: 'Amsterdam', limit: '10' });
      const parsed = new URL(url);

      expect(parsed.pathname).toBe('/api/events');
      expect(parsed.searchParams.get('city')).toBe('Amsterdam');
      expect(parsed.searchParams.get('limit')).toBe('10');
    });

    it('keeps absolute URLs unchanged while appending params', () => {
      const url = buildRequestUrl('https://example.com/resource', { q: 'music' });
      const parsed = new URL(url);

      expect(parsed.origin).toBe('https://example.com');
      expect(parsed.pathname).toBe('/resource');
      expect(parsed.searchParams.get('q')).toBe('music');
    });

    it('keeps /ingestion paths unprefixed', () => {
      const url = buildRequestUrl('/ingestion/status');
      expect(url).toBe('/ingestion/status');
    });
  });

  describe('buildRequestHeaders', () => {
    it('always includes Accept and preserves custom headers', () => {
      const headers = buildRequestHeaders({ Authorization: 'Bearer token' }, undefined);
      expect(headers).toEqual({
        Accept: 'application/json',
        Authorization: 'Bearer token',
      });
    });

    it('adds Content-Type for JSON bodies', () => {
      const headers = buildRequestHeaders({}, { ok: true });
      expect(headers['Content-Type']).toBe('application/json');
    });

    it('does not add Content-Type for FormData bodies', () => {
      const headers = buildRequestHeaders({}, new FormData());
      expect(headers['Content-Type']).toBeUndefined();
    });
  });

  describe('buildHeadersKey', () => {
    it('sorts keys for stable cache keys', () => {
      const key = buildHeadersKey({
        b: '2',
        a: '1',
      });

      expect(key).toBe('a:1|b:2');
    });
  });

  describe('parseResponseBody', () => {
    it('returns undefined for 204 responses', async () => {
      const response = new Response(null, { status: 204 });
      const value = await parseResponseBody<undefined>(response);
      expect(value).toBeUndefined();
    });

    it('returns parsed JSON for JSON responses', async () => {
      const response = new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      });

      const value = await parseResponseBody<{ ok: boolean }>(response);
      expect(value).toEqual({ ok: true });
    });

    it('returns empty object for non-JSON responses', async () => {
      const response = new Response('ok', {
        status: 200,
        headers: { 'content-type': 'text/plain' },
      });

      const value = await parseResponseBody<Record<string, never>>(response);
      expect(value).toEqual({});
    });
  });

  describe('parseApiErrorBody', () => {
    it('parses the canonical error envelope with string detail', () => {
      const body = parseApiErrorBody('{"detail":"Not found"}');
      expect(body).toEqual({ detail: 'Not found' });
    });

    // WP-09 regression: 422 envelopes must parse with the structured
    // `validation_issues` array alongside a string `detail`.
    it('preserves validation_issues on 422 envelopes', () => {
      const raw = JSON.stringify({
        detail: 'Request validation failed',
        validation_issues: [
          { loc: ['body', 'status'], msg: 'required', type: 'missing' },
        ],
      });
      const body = parseApiErrorBody(raw) as {
        detail: string;
        validation_issues: Array<Record<string, unknown>>;
      };
      expect(body.detail).toBe('Request validation failed');
      expect(Array.isArray(body.validation_issues)).toBe(true);
      expect(body.validation_issues).toHaveLength(1);
    });

    it('parses coded envelopes (RFC 8628 poll outcome) with detail + code', () => {
      const body = parseApiErrorBody(
        '{"detail":"Device pairing pending","code":"authorization_pending"}',
      ) as { detail: string; code: string };
      expect(body.detail).toBe('Device pairing pending');
      expect(body.code).toBe('authorization_pending');
    });

    it('falls back to the raw object for non-envelope JSON', () => {
      const body = parseApiErrorBody('{"error":"bad"}');
      expect(body).toEqual({ error: 'bad' });
    });

    it('keeps plain text bodies as-is', () => {
      const body = parseApiErrorBody('plain text');
      expect(body).toBe('plain text');
    });
  });
});
