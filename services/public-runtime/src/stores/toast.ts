import { dispatchToast, type ToastOptions } from '@/lib/toast/runtime';
import type { ToastType } from '@/lib/toast/variants';

export type { ToastType } from '@/lib/toast/variants';

/**
 * Show a success toast via the canonical SolidUI/Kobalte runtime.
 */
export function showSuccess(message: string, options?: ToastOptions): string {
  return dispatchToast('success', message, options);
}

/**
 * Show an error toast via the canonical SolidUI/Kobalte runtime.
 */
export function showError(message: string, options?: ToastOptions): string {
  return dispatchToast('error', message, options);
}

/**
 * Show an info toast via the canonical SolidUI/Kobalte runtime.
 */
export function showInfo(message: string, options?: ToastOptions): string {
  return dispatchToast('info', message, options);
}
