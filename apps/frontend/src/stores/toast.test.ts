import { createRoot } from 'solid-js';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  clearToasts,
  removeToast,
  showError,
  showInfo,
  showSuccess,
  showWarning,
  useToasts,
} from './toast';

describe('toast store', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    // Clear any existing toasts before each test
    clearToasts();
  });

  afterEach(() => {
    vi.useRealTimers();
    clearToasts();
  });

  describe('showSuccess', () => {
    it('adds a success toast with default duration', () => {
      createRoot((dispose) => {
        const toasts = useToasts();

        const id = showSuccess('Operation successful');

        expect(id).toMatch(/^toast-\d+-\d+$/);
        expect(toasts()).toHaveLength(1);
        expect(toasts()[0]).toMatchObject({
          type: 'success',
          message: 'Operation successful',
          duration: 4000,
        });

        dispose();
      });
    });

    it('respects custom duration', () => {
      createRoot((dispose) => {
        const toasts = useToasts();

        showSuccess('Quick toast', { duration: 1000 });

        expect(toasts()[0].duration).toBe(1000);

        dispose();
      });
    });
  });

  describe('showError', () => {
    it('adds an error toast with longer default duration', () => {
      createRoot((dispose) => {
        const toasts = useToasts();

        showError('Something went wrong');

        expect(toasts()).toHaveLength(1);
        expect(toasts()[0]).toMatchObject({
          type: 'error',
          message: 'Something went wrong',
          duration: 6000,
        });

        dispose();
      });
    });

    it('allows custom duration to override default', () => {
      createRoot((dispose) => {
        const toasts = useToasts();

        showError('Error', { duration: 10000 });

        expect(toasts()[0].duration).toBe(10000);

        dispose();
      });
    });
  });

  describe('showWarning', () => {
    it('adds a warning toast', () => {
      createRoot((dispose) => {
        const toasts = useToasts();

        showWarning('Be careful!');

        expect(toasts()[0]).toMatchObject({
          type: 'warning',
          message: 'Be careful!',
        });

        dispose();
      });
    });
  });

  describe('showInfo', () => {
    it('adds an info toast', () => {
      createRoot((dispose) => {
        const toasts = useToasts();

        showInfo('FYI...');

        expect(toasts()[0]).toMatchObject({
          type: 'info',
          message: 'FYI...',
        });

        dispose();
      });
    });
  });

  describe('auto-dismiss', () => {
    it('removes toast after duration elapses', () => {
      createRoot((dispose) => {
        const toasts = useToasts();

        showSuccess('Will disappear', { duration: 2000 });
        expect(toasts()).toHaveLength(1);

        vi.advanceTimersByTime(1999);
        expect(toasts()).toHaveLength(1);

        vi.advanceTimersByTime(1);
        expect(toasts()).toHaveLength(0);

        dispose();
      });
    });

    it('does not auto-dismiss when duration is 0', () => {
      createRoot((dispose) => {
        const toasts = useToasts();

        showSuccess('Permanent toast', { duration: 0 });
        expect(toasts()).toHaveLength(1);

        vi.advanceTimersByTime(100000);
        expect(toasts()).toHaveLength(1);

        dispose();
      });
    });
  });

  describe('removeToast', () => {
    it('removes specific toast by id', () => {
      createRoot((dispose) => {
        const toasts = useToasts();

        const id1 = showSuccess('First');
        const id2 = showInfo('Second');
        showWarning('Third');

        expect(toasts()).toHaveLength(3);

        removeToast(id1);
        expect(toasts()).toHaveLength(2);
        expect(toasts().find((t) => t.id === id1)).toBeUndefined();

        removeToast(id2);
        expect(toasts()).toHaveLength(1);
        expect(toasts()[0].message).toBe('Third');

        dispose();
      });
    });

    it('handles removing non-existent toast gracefully', () => {
      createRoot((dispose) => {
        const toasts = useToasts();

        showSuccess('Existing');
        expect(toasts()).toHaveLength(1);

        removeToast('non-existent-id');
        expect(toasts()).toHaveLength(1);

        dispose();
      });
    });
  });

  describe('clearToasts', () => {
    it('removes all toasts', () => {
      createRoot((dispose) => {
        const toasts = useToasts();

        showSuccess('One');
        showError('Two');
        showWarning('Three');
        expect(toasts()).toHaveLength(3);

        clearToasts();
        expect(toasts()).toHaveLength(0);

        dispose();
      });
    });
  });

  describe('multiple toasts', () => {
    it('maintains correct order (FIFO)', () => {
      createRoot((dispose) => {
        const toasts = useToasts();

        showSuccess('First');
        showInfo('Second');
        showWarning('Third');

        const messages = toasts().map((t) => t.message);
        expect(messages).toEqual(['First', 'Second', 'Third']);

        dispose();
      });
    });

    it('generates unique ids for each toast', () => {
      createRoot((dispose) => {
        const toasts = useToasts();

        const id1 = showSuccess('One');
        const id2 = showSuccess('Two');
        const id3 = showSuccess('Three');

        expect(id1).not.toBe(id2);
        expect(id2).not.toBe(id3);
        expect(id1).not.toBe(id3);

        const ids = toasts().map((t) => t.id);
        expect(new Set(ids).size).toBe(3);

        dispose();
      });
    });
  });
});
