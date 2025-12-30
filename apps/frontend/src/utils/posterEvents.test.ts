import { describe, it, expect, beforeEach } from 'vitest';
import { dispatchPosterPublished, onPosterPublished } from './posterEvents';

describe('posterEvents', () => {
  beforeEach(() => {
    if (typeof window !== 'undefined') {
      window.dispatchEvent(new Event('reset'));
    }
  });

  it('dispatches and receives poster published events', () => {
    const received: string[] = [];

    const cleanup = onPosterPublished((detail) => {
      received.push(detail.posterId);
    });

    dispatchPosterPublished('poster-123');

    cleanup();

    expect(received).toEqual(['poster-123']);
  });

  it('ignores events without posterId detail', () => {
    const received: string[] = [];
    const cleanup = onPosterPublished((detail) => {
      received.push(detail.posterId);
    });

    window.dispatchEvent(new CustomEvent('poster:published', { detail: {} }));

    cleanup();

    expect(received).toEqual([]);
  });
});
