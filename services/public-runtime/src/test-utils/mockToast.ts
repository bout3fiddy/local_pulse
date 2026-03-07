import { vi } from 'vitest';
import type { ToastType } from '@/lib/toast/variants';

interface Toast {
  id: string;
  type: ToastType;
  message: string;
  duration: number;
}

const DEFAULT_TOAST_DURATION = 4000;

type MockToastInput = {
  id: string;
  type: ToastType;
  message: string;
  duration?: number;
};

type ToastMessageArgs = [message: string, options?: { duration?: number }];

export const toastStoreMock = {
  state: {
    toasts: [] as Toast[],
  },
  showSuccess: vi.fn(),
  showError: vi.fn(),
  showWarning: vi.fn(),
  showInfo: vi.fn(),
  removeToast: vi.fn(),
};

export const mockToastStore = () => ({
  useToasts: () => () => toastStoreMock.state.toasts,
  removeToast: (id: string) => toastStoreMock.removeToast(id),
  showSuccess: (...args: ToastMessageArgs) => toastStoreMock.showSuccess(...args),
  showError: (...args: ToastMessageArgs) => toastStoreMock.showError(...args),
  showWarning: (...args: ToastMessageArgs) => toastStoreMock.showWarning(...args),
  showInfo: (...args: ToastMessageArgs) => toastStoreMock.showInfo(...args),
});

export function setMockToasts(toasts: MockToastInput[]): void {
  toastStoreMock.state.toasts = toasts.map((toast) => ({
    ...toast,
    duration: toast.duration ?? DEFAULT_TOAST_DURATION,
  }));
}

export function resetMockToastStore(): void {
  toastStoreMock.state.toasts = [];
  toastStoreMock.showSuccess.mockReset();
  toastStoreMock.showError.mockReset();
  toastStoreMock.showWarning.mockReset();
  toastStoreMock.showInfo.mockReset();
  toastStoreMock.removeToast.mockReset();
}
