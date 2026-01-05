import { createRoot } from 'solid-js';
import { describe, expect, it } from 'vitest';
import { useImageLoader } from './useImageLoader';

describe('useImageLoader', () => {
  it('initializes with loaded and error as false', () => {
    createRoot((dispose) => {
      const state = useImageLoader();

      expect(state.loaded()).toBe(false);
      expect(state.error()).toBe(false);

      dispose();
    });
  });

  it('sets loaded to true when onLoad is called', () => {
    createRoot((dispose) => {
      const state = useImageLoader();

      expect(state.loaded()).toBe(false);
      state.onLoad();
      expect(state.loaded()).toBe(true);

      dispose();
    });
  });

  it('sets error to true when onError is called', () => {
    createRoot((dispose) => {
      const state = useImageLoader();

      expect(state.error()).toBe(false);
      state.onError();
      expect(state.error()).toBe(true);

      dispose();
    });
  });

  it('can have both loaded and error set independently', () => {
    createRoot((dispose) => {
      const state = useImageLoader();

      state.onLoad();
      state.onError();

      expect(state.loaded()).toBe(true);
      expect(state.error()).toBe(true);

      dispose();
    });
  });

  it('creates independent state for each hook instance', () => {
    createRoot((dispose) => {
      const state1 = useImageLoader();
      const state2 = useImageLoader();

      state1.onLoad();

      expect(state1.loaded()).toBe(true);
      expect(state2.loaded()).toBe(false);

      dispose();
    });
  });
});
