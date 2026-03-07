import { createRoot } from 'solid-js';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { useAdvancedSettings } from './useAdvancedSettings';

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe('useAdvancedSettings', () => {
  it('initializes all toggle signals as false', () => {
    createRoot((dispose) => {
      const settings = useAdvancedSettings();

      expect(settings.mobileContentsOpen()).toBe(false);
      expect(settings.transportEnvelopeOpen()).toBe(false);
      expect(settings.startupChecklistOpen()).toBe(false);

      dispose();
    });
  });

  it('toggles mobileContentsOpen', () => {
    createRoot((dispose) => {
      const settings = useAdvancedSettings();

      settings.setMobileContentsOpen(true);
      expect(settings.mobileContentsOpen()).toBe(true);

      settings.setMobileContentsOpen(false);
      expect(settings.mobileContentsOpen()).toBe(false);

      dispose();
    });
  });

  it('toggles transportEnvelopeOpen via setter function', () => {
    createRoot((dispose) => {
      const settings = useAdvancedSettings();

      settings.setTransportEnvelopeOpen((prev) => !prev);
      expect(settings.transportEnvelopeOpen()).toBe(true);

      settings.setTransportEnvelopeOpen((prev) => !prev);
      expect(settings.transportEnvelopeOpen()).toBe(false);

      dispose();
    });
  });

  it('toggles startupChecklistOpen', () => {
    createRoot((dispose) => {
      const settings = useAdvancedSettings();

      settings.setStartupChecklistOpen(true);
      expect(settings.startupChecklistOpen()).toBe(true);

      dispose();
    });
  });

  it('runWithoutScrollJump executes the action', () => {
    createRoot((dispose) => {
      const settings = useAdvancedSettings();
      let actionCalled = false;

      settings.runWithoutScrollJump(() => {
        actionCalled = true;
      });

      expect(actionCalled).toBe(true);

      dispose();
    });
  });

  it('runWithoutScrollJump schedules scroll restoration when scrollY is above threshold', () => {
    vi.useFakeTimers();

    createRoot((dispose) => {
      const settings = useAdvancedSettings();

      const originalScrollYDescriptor = Object.getOwnPropertyDescriptor(window, 'scrollY');
      let mockedScrollY = 720;

      Object.defineProperty(window, 'scrollY', {
        configurable: true,
        get: () => mockedScrollY,
      });

      const scrollToSpy = vi
        .spyOn(window, 'scrollTo')
        .mockImplementation((options: ScrollToOptions | number, y?: number) => {
          if (typeof options === 'object' && options !== null) {
            mockedScrollY = Number(options.top ?? mockedScrollY);
            return;
          }
          if (typeof y === 'number') {
            mockedScrollY = y;
          }
        });

      try {
        settings.runWithoutScrollJump(() => {
          mockedScrollY = 0;
        });

        vi.advanceTimersByTime(400);

        expect(scrollToSpy).toHaveBeenCalledWith({ top: 720, left: 0, behavior: 'auto' });
      } finally {
        if (originalScrollYDescriptor) {
          Object.defineProperty(window, 'scrollY', originalScrollYDescriptor);
        }
        dispose();
      }
    });
  });

  it('runWithoutScrollJump skips restoration when scrollY is below threshold', () => {
    vi.useFakeTimers();

    createRoot((dispose) => {
      const settings = useAdvancedSettings();

      const originalScrollYDescriptor = Object.getOwnPropertyDescriptor(window, 'scrollY');
      Object.defineProperty(window, 'scrollY', {
        configurable: true,
        get: () => 20,
      });

      const scrollToSpy = vi.spyOn(window, 'scrollTo').mockImplementation(() => {});

      try {
        settings.runWithoutScrollJump(() => {
          // action that doesn't change scroll
        });

        vi.advanceTimersByTime(400);

        expect(scrollToSpy).not.toHaveBeenCalled();
      } finally {
        if (originalScrollYDescriptor) {
          Object.defineProperty(window, 'scrollY', originalScrollYDescriptor);
        }
        dispose();
      }
    });
  });
});
