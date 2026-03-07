import { vi } from 'vitest';

type ToastMessageArgs = [message: string, options?: { duration?: number }];

export const toastStoreMock = {
  showSuccess: vi.fn(),
  showError: vi.fn(),
  showInfo: vi.fn(),
};

export const mockToastStore = () => ({
  showSuccess: (...args: ToastMessageArgs) => toastStoreMock.showSuccess(...args),
  showError: (...args: ToastMessageArgs) => toastStoreMock.showError(...args),
  showInfo: (...args: ToastMessageArgs) => toastStoreMock.showInfo(...args),
});

export function resetMockToastStore(): void {
  toastStoreMock.showSuccess.mockReset();
  toastStoreMock.showError.mockReset();
  toastStoreMock.showInfo.mockReset();
}
