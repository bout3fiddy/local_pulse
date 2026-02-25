import { describe, expect, it, vi, beforeEach } from 'vitest';
import {
  clearToasts,
  removeToast,
  showError,
  showInfo,
  showSuccess,
  showWarning,
  useToasts,
} from './toast';

const { showToastMock } = vi.hoisted(() => ({ showToastMock: vi.fn() }));

vi.mock('@design-system/components/solidui/toast', () => ({
  showToast: (options: unknown) => showToastMock(options),
}));

describe('toast store compatibility facade', () => {
  beforeEach(() => {
    showToastMock.mockReset();
  });

  it('dispatches success to the canonical toaster runtime', () => {
    const id = showSuccess('Operation successful');

    expect(id).toMatch(/^toast-\d+-\d+$/);
    expect(showToastMock).toHaveBeenCalledWith(
      expect.objectContaining({
        description: 'Operation successful',
        variant: 'success',
        duration: 4000,
      })
    );
  });

  it('dispatches error with longer default duration', () => {
    showError('Something went wrong');

    expect(showToastMock).toHaveBeenCalledWith(
      expect.objectContaining({
        description: 'Something went wrong',
        variant: 'error',
        duration: 6000,
      })
    );
  });

  it('respects custom duration', () => {
    showWarning('Careful', { duration: 1200 });

    expect(showToastMock).toHaveBeenCalledWith(
      expect.objectContaining({
        description: 'Careful',
        variant: 'warning',
        duration: 1200,
      })
    );
  });

  it('dispatches info variant', () => {
    showInfo('FYI');

    expect(showToastMock).toHaveBeenCalledWith(
      expect.objectContaining({
        description: 'FYI',
        variant: 'info',
        duration: 4000,
      })
    );
  });

  it('keeps legacy helper methods as safe no-ops', () => {
    expect(() => removeToast('missing-id')).not.toThrow();
    expect(() => clearToasts()).not.toThrow();
    expect(useToasts()()).toEqual([]);
  });

  it('returns unique ids for each dispatched toast', () => {
    const id1 = showSuccess('One');
    const id2 = showSuccess('Two');
    const id3 = showSuccess('Three');

    expect(id1).not.toBe(id2);
    expect(id2).not.toBe(id3);
    expect(id1).not.toBe(id3);
  });
});
