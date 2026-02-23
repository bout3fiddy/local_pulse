import { createRoot, createSignal } from 'solid-js';
import { describe, expect, it, vi } from 'vitest';
import { useBackdropClose } from './EventExpansion.hooks';

describe('useBackdropClose', () => {
  it('does not close immediately when backdrop is clicked in the same tick as open', async () => {
    const onClose = vi.fn();
    let now = 10_000;
    const nowSpy = vi.spyOn(Date, 'now').mockImplementation(() => now);

    await createRoot(async (dispose) => {
      const [open, setOpen] = createSignal(false);
      const { handleBackdropClick } = useBackdropClose(open, onClose);

      setOpen(true);
      handleBackdropClick();
      expect(onClose).not.toHaveBeenCalled();

      await Promise.resolve();
      now += 300;
      handleBackdropClick();
      expect(onClose).toHaveBeenCalledTimes(1);

      dispose();
    });

    nowSpy.mockRestore();
  });

  it('respects the backdrop guard threshold after open', async () => {
    const onClose = vi.fn();
    let now = 20_000;
    const nowSpy = vi.spyOn(Date, 'now').mockImplementation(() => now);

    await createRoot(async (dispose) => {
      const [open, setOpen] = createSignal(false);
      const { handleBackdropClick } = useBackdropClose(open, onClose);

      setOpen(true);
      await Promise.resolve();

      now += 100;
      handleBackdropClick();
      expect(onClose).not.toHaveBeenCalled();

      now += 200;
      handleBackdropClick();
      expect(onClose).toHaveBeenCalledTimes(1);

      dispose();
    });

    nowSpy.mockRestore();
  });
});
