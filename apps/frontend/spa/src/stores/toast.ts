/**
 * Toast notification store using SolidJS reactive primitives.
 * 
 * Provides a simple toast notification system for displaying
 * success, error, warning, and info messages.
 */

import { createSignal } from 'solid-js';

export type ToastType = 'success' | 'error' | 'warning' | 'info';

export interface Toast {
  id: string;
  type: ToastType;
  message: string;
  duration: number;
}

interface ToastOptions {
  duration?: number;
}

const DEFAULT_DURATION = 4000;

const [toasts, setToasts] = createSignal<Toast[]>([]);

let toastCounter = 0;

function generateId(): string {
  return `toast-${++toastCounter}-${Date.now()}`;
}

function addToast(type: ToastType, message: string, options: ToastOptions = {}): string {
  const id = generateId();
  const duration = options.duration ?? DEFAULT_DURATION;

  const toast: Toast = {
    id,
    type,
    message,
    duration,
  };

  setToasts((prev) => [...prev, toast]);

  if (duration > 0) {
    setTimeout(() => {
      removeToast(id);
    }, duration);
  }

  return id;
}

/**
 * Remove a toast by ID.
 */
export function removeToast(id: string): void {
  setToasts((prev) => prev.filter((toast) => toast.id !== id));
}

/**
 * Clear all toasts.
 */
export function clearToasts(): void {
  setToasts([]);
}

/**
 * Show a success toast.
 */
export function showSuccess(message: string, options?: ToastOptions): string {
  return addToast('success', message, options);
}

/**
 * Show an error toast.
 */
export function showError(message: string, options?: ToastOptions): string {
  return addToast('error', message, { duration: 6000, ...options });
}

/**
 * Show a warning toast.
 */
export function showWarning(message: string, options?: ToastOptions): string {
  return addToast('warning', message, options);
}

/**
 * Show an info toast.
 */
export function showInfo(message: string, options?: ToastOptions): string {
  return addToast('info', message, options);
}

/**
 * Get current toasts as a reactive signal.
 */
export function useToasts(): typeof toasts {
  return toasts;
}
