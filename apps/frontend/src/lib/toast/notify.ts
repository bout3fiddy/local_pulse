import type { JSX } from 'solid-js';
import { showToast, showToastPromise } from '@/components/solidui/toast';
import { showError, showInfo, showSuccess, showWarning } from '@/stores/toast';
import { toSolidToastVariant, toStoreToastType, type ToastVariant } from './variants';

export type NotifyRenderer = 'auto' | 'legacy' | 'solid';

export type NotifyOptions = {
  message?: JSX.Element;
  title?: JSX.Element;
  description?: JSX.Element;
  variant?: ToastVariant;
  duration?: number;
  renderer?: NotifyRenderer;
};

export type NotifyPromiseOptions<T, U> = {
  loading?: JSX.Element;
  success?: (data: T) => JSX.Element;
  error?: (error: U) => JSX.Element;
  duration?: number;
};

type NotifyShorthandOptions = Omit<NotifyOptions, 'message' | 'variant'>;

const storeNotifyByType = {
  success: showSuccess,
  error: showError,
  warning: showWarning,
  info: showInfo,
} as const;

function asText(value?: JSX.Element): string | null {
  if (typeof value === 'string') return value;
  if (typeof value === 'number') return `${value}`;
  return null;
}

function resolveLegacyMessage(options: NotifyOptions): string | null {
  return asText(options.message) ?? asText(options.description) ?? asText(options.title);
}

function resolveRenderer(options: NotifyOptions): Exclude<NotifyRenderer, 'auto'> {
  if (options.renderer && options.renderer !== 'auto') {
    return options.renderer;
  }
  if (options.title !== undefined || options.description !== undefined) {
    return 'solid';
  }
  return 'legacy';
}

function dispatchNotify(options: NotifyOptions): string | void {
  const renderer = resolveRenderer(options);

  if (renderer === 'legacy') {
    const message = resolveLegacyMessage(options);
    if (message) {
      const notifyLegacy = storeNotifyByType[toStoreToastType(options.variant)];
      return notifyLegacy(message, { duration: options.duration });
    }
  }

  showToast({
    title: options.title,
    description: options.description ?? options.message,
    variant: toSolidToastVariant(options.variant),
    duration: options.duration,
  });
}

function baseNotify(message: string, options?: Omit<NotifyOptions, 'message'>): string | void;
function baseNotify(options: NotifyOptions): string | void;
function baseNotify(
  input: string | NotifyOptions,
  options?: Omit<NotifyOptions, 'message'>,
): string | void {
  if (typeof input === 'string') {
    return dispatchNotify({ ...options, message: input });
  }
  return dispatchNotify(input);
}

export function notifyPromise<T, U>(
  promise: Promise<T> | (() => Promise<T>),
  options: NotifyPromiseOptions<T, U>,
) {
  return showToastPromise<T, U>(promise, options);
}

type NotifyFn = {
  (message: string, options?: Omit<NotifyOptions, 'message'>): string | void;
  (options: NotifyOptions): string | void;
  success: (message: string, options?: NotifyShorthandOptions) => string | void;
  error: (message: string, options?: NotifyShorthandOptions) => string | void;
  warning: (message: string, options?: NotifyShorthandOptions) => string | void;
  info: (message: string, options?: NotifyShorthandOptions) => string | void;
  promise: typeof notifyPromise;
};

export const notify = Object.assign(baseNotify, {
  success: (message: string, options?: NotifyShorthandOptions) =>
    baseNotify(message, { ...options, variant: 'success' }),
  error: (message: string, options?: NotifyShorthandOptions) =>
    baseNotify(message, { ...options, variant: 'error' }),
  warning: (message: string, options?: NotifyShorthandOptions) =>
    baseNotify(message, { ...options, variant: 'warning' }),
  info: (message: string, options?: NotifyShorthandOptions) =>
    baseNotify(message, { ...options, variant: 'info' }),
  promise: notifyPromise,
}) as NotifyFn;
