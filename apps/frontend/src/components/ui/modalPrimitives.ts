export type ModalSize = 'sm' | 'md' | 'lg' | 'xl';

export const MODAL_SIZE_CLASS: Record<ModalSize, string> = {
  sm: 'max-w-sm',
  md: 'max-w-md',
  lg: 'max-w-lg',
  xl: 'max-w-xl',
};

export const MODAL_SURFACE_BASE_CLASS =
  'modal-content w-full border border-border bg-bg-primary rounded-lg';

export function buildModalSurfaceClass(options: {
  size: ModalSize;
  mobileSheet: boolean;
  scrollable: boolean;
}): string {
  const sheetClass = options.mobileSheet ? ' modal-content--sheet' : '';
  const base = `${MODAL_SURFACE_BASE_CLASS}${sheetClass} ${MODAL_SIZE_CLASS[options.size]}`;
  if (options.scrollable) {
    return `${base} max-h-[90vh] flex flex-col overflow-hidden`;
  }
  return `${base} p-6`;
}
