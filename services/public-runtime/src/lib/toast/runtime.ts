import { showToast } from '@/design-system/primitives/Toast';
import { toSolidToastVariant, type ToastType } from '@/design-system/lib/toast/variants';

export interface ToastOptions {
  duration?: number;
}

const DEFAULT_DURATION_MS = 4000;
const ERROR_DURATION_MS = 6000;

let toastCounter = 0;

function nextToastId(): string {
  toastCounter += 1;
  return `toast-${toastCounter}-${Date.now()}`;
}

function resolveDuration(type: ToastType, options?: ToastOptions): number {
  if (typeof options?.duration === 'number') {
    return options.duration;
  }
  if (type === 'error') {
    return ERROR_DURATION_MS;
  }
  return DEFAULT_DURATION_MS;
}

function dispatchToast(type: ToastType, message: string, options?: ToastOptions): string {
  const id = nextToastId();
  showToast({
    description: message,
    variant: toSolidToastVariant(type),
    duration: resolveDuration(type, options),
  });
  return id;
}

/** Show a success toast. */
export function showSuccess(message: string, options?: ToastOptions): string {
  return dispatchToast('success', message, options);
}

/** Show an error toast. */
export function showError(message: string, options?: ToastOptions): string {
  return dispatchToast('error', message, options);
}
