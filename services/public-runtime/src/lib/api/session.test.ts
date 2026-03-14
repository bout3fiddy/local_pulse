import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  authHeadersFromOptionalToken,
  optionalAuthHeadersFromToken,
  requireAccessToken,
  requireAuthHeaders,
  requireAuthHeadersFromToken,
  requireProvidedToken,
} from './session';

const authState = vi.hoisted(() => ({ token: 'token-123' as string | null }));
const buildAuthHeadersMock = vi.hoisted(() =>
  vi.fn((token: string) => ({ Authorization: `Bearer ${token}` }))
);

vi.mock('@/stores/auth', () => ({
  getAccessToken: () => authState.token,
  isAuthBypassed: () => false,
}));

vi.mock('./auth', () => ({
  buildAuthHeaders: (token: string) => buildAuthHeadersMock(token),
}));

describe('api session helpers', () => {
  beforeEach(() => {
    authState.token = 'token-123';
    buildAuthHeadersMock.mockClear();
  });

  it('returns access token when authenticated', () => {
    expect(requireAccessToken()).toBe('token-123');
  });

  it('throws when token is missing', () => {
    authState.token = null;
    expect(() => requireAccessToken()).toThrow('Not authenticated');
  });

  it('builds auth headers from the required token', () => {
    expect(requireAuthHeaders()).toEqual({ Authorization: 'Bearer token-123' });
    expect(buildAuthHeadersMock).toHaveBeenCalledWith('token-123');
  });

  it('validates and returns provided tokens', () => {
    expect(requireProvidedToken('abc')).toBe('abc');
    expect(() => requireProvidedToken('')).toThrow('Not authenticated');
    expect(() => requireProvidedToken(null)).toThrow('Not authenticated');
  });

  it('builds auth headers from explicit tokens', () => {
    expect(requireAuthHeadersFromToken('token-xyz')).toEqual({
      Authorization: 'Bearer token-xyz',
    });
    expect(buildAuthHeadersMock).toHaveBeenCalledWith('token-xyz');
  });

  it('builds optional auth headers without requiring a token', () => {
    expect(authHeadersFromOptionalToken('token-opt')).toEqual({
      Authorization: 'Bearer token-opt',
    });
    expect(authHeadersFromOptionalToken(null)).toEqual({});
    expect(buildAuthHeadersMock).toHaveBeenCalledWith('token-opt');
    expect(buildAuthHeadersMock).toHaveBeenCalledTimes(1);
  });

  it('returns optional auth headers as undefined when token is absent', () => {
    expect(optionalAuthHeadersFromToken('token-opt')).toEqual({
      Authorization: 'Bearer token-opt',
    });
    expect(optionalAuthHeadersFromToken(undefined)).toBeUndefined();
  });
});
