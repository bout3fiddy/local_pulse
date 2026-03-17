import { createRoot, createSignal } from 'solid-js';
import { describe, expect, it, vi } from 'vitest';
import { storeSignalValue } from './storeSignalValue';

describe('storeSignalValue', () => {
  it('stores function values without invoking them', () => {
    createRoot((dispose) => {
      const [commit, setCommit] = createSignal<(() => Promise<void>) | null>(null);
      const deferredCommit = vi.fn(async () => {});

      storeSignalValue(setCommit, deferredCommit);

      expect(deferredCommit).not.toHaveBeenCalled();
      expect(commit()).toBe(deferredCommit);

      dispose();
    });
  });
});
