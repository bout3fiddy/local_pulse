export type ToastType = 'success' | 'error' | 'warning' | 'info';

export const TOAST_VARIANTS = [
  'default',
  'success',
  'info',
  'warning',
  'error',
  'destructive',
] as const;

export type ToastVariant = (typeof TOAST_VARIANTS)[number];

type ToastVariantMeta = {
  solidVariant: ToastVariant;
};

const TOAST_VARIANT_META: Record<ToastVariant, ToastVariantMeta> = {
  default: { solidVariant: 'default' },
  success: { solidVariant: 'success' },
  info: { solidVariant: 'info' },
  warning: { solidVariant: 'warning' },
  error: { solidVariant: 'error' },
  destructive: { solidVariant: 'destructive' },
};

function normalizeToastVariant(variant?: string | null): ToastVariant {
  if (!variant) return 'default';
  if (variant in TOAST_VARIANT_META) {
    return variant as ToastVariant;
  }
  return 'default';
}

export function toSolidToastVariant(variant?: string | null): ToastVariant {
  return TOAST_VARIANT_META[normalizeToastVariant(variant)].solidVariant;
}
