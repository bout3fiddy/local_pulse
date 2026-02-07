import { describe, it, expect, beforeEach } from 'vitest';
import {
  dispatchPosterPublished,
  onPosterPublished,
  dispatchPosterDeleted,
  onPosterDeleted,
  dispatchPosterLiked,
  dispatchPosterUnliked,
  onPosterLiked,
  onPosterUnliked,
} from './posterEvents';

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

  it('dispatches and receives poster deleted events', () => {
    const received: string[] = [];

    const cleanup = onPosterDeleted((detail) => {
      received.push(detail.posterId);
    });

    dispatchPosterDeleted('poster-999');

    cleanup();

    expect(received).toEqual(['poster-999']);
  });

  it('ignores deleted events without posterId detail', () => {
    const received: string[] = [];
    const cleanup = onPosterDeleted((detail) => {
      received.push(detail.posterId);
    });

    window.dispatchEvent(new CustomEvent('poster:deleted', { detail: {} }));

    cleanup();

    expect(received).toEqual([]);
  });

  it('dispatches and receives poster liked events', () => {
    const received: string[] = [];

    const cleanup = onPosterLiked((detail) => {
      received.push(detail.posterId);
    });

    dispatchPosterLiked('poster-456');

    cleanup();

    expect(received).toEqual(['poster-456']);
  });

  it('dispatches and receives poster unliked events', () => {
    const received: string[] = [];

    const cleanup = onPosterUnliked((detail) => {
      received.push(detail.posterId);
    });

    dispatchPosterUnliked('poster-789');

    cleanup();

    expect(received).toEqual(['poster-789']);
  });

  it('ignores liked events without posterId detail', () => {
    const received: string[] = [];
    const cleanup = onPosterLiked((detail) => {
      received.push(detail.posterId);
    });

    window.dispatchEvent(new CustomEvent('poster:liked', { detail: {} }));

    cleanup();

    expect(received).toEqual([]);
  });

  it('ignores unliked events without posterId detail', () => {
    const received: string[] = [];
    const cleanup = onPosterUnliked((detail) => {
      received.push(detail.posterId);
    });

    window.dispatchEvent(new CustomEvent('poster:unliked', { detail: {} }));

    cleanup();

    expect(received).toEqual([]);
  });
});
