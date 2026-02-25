import { describe, it, expect, beforeEach, afterEach } from 'vitest';
import { setAuthIntent, consumeAuthIntent, clearAuthIntent } from './authIntent';

describe('authIntent utils', () => {
  const createStorageMock = () => {
    let store: Record<string, string> = {};
    return {
      getItem: (key: string) => (key in store ? store[key] : null),
      setItem: (key: string, value: string) => {
        store[key] = value;
      },
      removeItem: (key: string) => {
        delete store[key];
      },
      clear: () => {
        store = {};
      },
    };
  };

  beforeEach(() => {
    const mock = createStorageMock();
    Object.defineProperty(globalThis, 'localStorage', {
      value: mock,
      configurable: true,
    });
    mock.clear();
  });

  afterEach(() => {
    localStorage.clear();
  });

  it('stores and consumes intent', () => {
    setAuthIntent('upload');
    const intent = consumeAuthIntent();

    expect(intent).toBe('upload');
    expect(consumeAuthIntent()).toBeNull();
  });

  it('clears intent without consuming', () => {
    setAuthIntent('upload');
    clearAuthIntent();

    expect(consumeAuthIntent()).toBeNull();
  });
});
