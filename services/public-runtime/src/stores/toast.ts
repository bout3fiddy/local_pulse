import type { Accessor } from 'solid-js';
import { dispatchToast, type ToastOptions } from '@/lib/toast/runtime';
import type { ToastType } from '@/lib/toast/variants';

export type { ToastType } from '@/lib/toast/variants';

export interface Toast {
  id: string;
  type: ToastType;
  message: string;
  duration: number;
}

const EMPTY_TOASTS: Toast[] = [];
const emptyToastAccessor: Accessor<Toast[]> = () => EMPTY_TOASTS;

/**
 * Legacy compatibility method retained for existing callsites/tests.
 * Active toast rendering is handled by the SolidUI/Kobalte toaster runtime.
 */
export function removeToast(_id: string): void {
  // No-op: runtime-managed toasts own lifecycle and dismissal behavior.
}

/**
 * Legacy compatibility method retained for existing callsites/tests.
 * Active toast rendering is handled by the SolidUI/Kobalte toaster runtime.
 */
export function clearToasts(): void {
  // No-op: runtime-managed toasts own lifecycle and dismissal behavior.
}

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
 * Show a warning toast via the canonical SolidUI/Kobalte runtime.
 */
export function showWarning(message: string, options?: ToastOptions): string {
  return dispatchToast('warning', message, options);
}

/**
 * Show an info toast via the canonical SolidUI/Kobalte runtime.
 */
export function showInfo(message: string, options?: ToastOptions): string {
  return dispatchToast('info', message, options);
}

/**
 * Legacy compatibility method retained for existing callsites/tests.
 * Active toast rendering is handled by the SolidUI/Kobalte toaster runtime.
 */
export function useToasts(): Accessor<Toast[]> {
  return emptyToastAccessor;
}
