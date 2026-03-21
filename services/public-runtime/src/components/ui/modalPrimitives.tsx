import { Show, type JSX } from 'solid-js';

export type ModalSize = 'sm' | 'md' | 'lg' | 'xl';

export const MODAL_SIZE_CLASS: Record<ModalSize, string> = {
  sm: 'max-w-sm',
  md: 'max-w-md',
  lg: 'max-w-lg',
  xl: 'max-w-xl',
};

export const MODAL_SURFACE_BASE_CLASS =
  'modal-content w-full border border-border bg-bg-primary';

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

/* ── Surface class presets ─────────────────────────────────────────── */

/** Standard md modal with mobile sheet, non-scrollable (p-6 padding). */
export const MODAL_SURFACE_MD = buildModalSurfaceClass({
  size: 'md',
  mobileSheet: true,
  scrollable: false,
});

/** Standard md modal with mobile sheet, scrollable (flex column layout). */
export const MODAL_SURFACE_MD_SCROLLABLE = buildModalSurfaceClass({
  size: 'md',
  mobileSheet: true,
  scrollable: true,
});

/** Standard md modal without mobile sheet, scrollable (flex column layout). */
export const MODAL_SURFACE_MD_SCROLLABLE_NO_SHEET = buildModalSurfaceClass({
  size: 'md',
  mobileSheet: false,
  scrollable: true,
});

/** Shared warm modal surface used for elevated utility sheets like calendar actions. */
export const MODAL_SURFACE_WARM_CLASS = 'modal-surface--warm';

/** Standard md modal with mobile sheet plus the shared warm surface treatment. */
export const MODAL_SURFACE_MD_WARM = `${MODAL_SURFACE_MD} ${MODAL_SURFACE_WARM_CLASS}`;

/* ── Leaf primitives ───────────────────────────────────────────────── */

const HEADER_TITLE_CLASS =
  'font-mono text-sm font-bold uppercase tracking-wider text-action-primary';

interface ModalCloseButtonProps {
  onClose: () => void;
}

/** Standalone close button for modals. Uses the `close-btn` CSS class. */
export function ModalCloseButton(props: ModalCloseButtonProps) {
  return (
    <button
      type="button"
      onClick={() => props.onClose()}
      class="close-btn"
      aria-label="Close"
    />
  );
}

interface ModalHeaderProps {
  title: string;
  titleSuffix?: string;
  onClose: () => void;
  /** Override the wrapper class. Defaults to `"flex items-center justify-between mb-4"`. */
  class?: string;
  children?: JSX.Element;
}

/**
 * Composable modal header with title, optional suffix, and close button.
 * Renders children (if any) after the title row.
 */
export function ModalHeader(props: ModalHeaderProps) {
  const wrapperClass = () =>
    props.class ?? 'flex items-center justify-between mb-4';

  return (
    <div class={wrapperClass()}>
      <h2 class={HEADER_TITLE_CLASS}>
        {props.title}
        <Show when={props.titleSuffix}>
          <span class="ml-2 font-normal normal-case text-fg-secondary">
            {props.titleSuffix}
          </span>
        </Show>
      </h2>
      <ModalCloseButton onClose={props.onClose} />
    </div>
  );
}
