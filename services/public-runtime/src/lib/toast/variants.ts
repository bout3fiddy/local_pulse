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
export type ToastTone = 'success' | 'info' | 'warning' | 'error';

type ToastVariantMeta = {
  tone: ToastTone;
  storeType: ToastType;
  solidVariant: ToastVariant;
  dataVariant: ToastType | 'default';
};

const TOAST_VARIANT_META: Record<ToastVariant, ToastVariantMeta> = {
  default: {
    tone: 'info',
    storeType: 'info',
    solidVariant: 'default',
    dataVariant: 'default',
  },
  success: {
    tone: 'success',
    storeType: 'success',
    solidVariant: 'success',
    dataVariant: 'success',
  },
  info: {
    tone: 'info',
    storeType: 'info',
    solidVariant: 'info',
    dataVariant: 'info',
  },
  warning: {
    tone: 'warning',
    storeType: 'warning',
    solidVariant: 'warning',
    dataVariant: 'warning',
  },
  error: {
    tone: 'error',
    storeType: 'error',
    solidVariant: 'error',
    dataVariant: 'error',
  },
  destructive: {
    tone: 'error',
    storeType: 'error',
    solidVariant: 'destructive',
    dataVariant: 'error',
  },
};

const TOAST_TYPES: readonly ToastType[] = ['success', 'error', 'warning', 'info'];

export function isToastType(value: string): value is ToastType {
  return TOAST_TYPES.includes(value as ToastType);
}

export function normalizeToastVariant(variant?: string | null): ToastVariant {
  if (!variant) return 'default';
  if (variant in TOAST_VARIANT_META) {
    return variant as ToastVariant;
  }
  return 'default';
}

export function variantFromToastType(type: ToastType): ToastVariant {
  return type;
}

export function resolveToastVariantMeta(variant?: string | null): ToastVariantMeta {
  const normalized = normalizeToastVariant(variant);
  return TOAST_VARIANT_META[normalized];
}

export function toStoreToastType(variant?: string | null): ToastType {
  return resolveToastVariantMeta(variant).storeType;
}

export function toSolidToastVariant(variant?: string | null): ToastVariant {
  return resolveToastVariantMeta(variant).solidVariant;
}

export function toToastDataVariant(variant?: string | null): ToastType | 'default' {
  return resolveToastVariantMeta(variant).dataVariant;
}
