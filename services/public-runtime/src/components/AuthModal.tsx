import { Show } from 'solid-js';
import AuthPanel from '@/components/AuthPanel';
import { useMobile } from '@/design-system/hooks/useMobile';
import ModalShell from '@/design-system/primitives/ModalShell';
import { buildModalSurfaceClass } from '@/design-system/primitives/modalPrimitives';

interface AuthModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Optional mobile-only context line (e.g. "to publish your event"). */
  titleSuffix?: string;
}

/**
 * Auth modal intentionally has no title — the SIGN IN button inside
 * AuthPanel is self-explanatory and a heading would be redundant.
 */
function AuthModal(props: AuthModalProps) {
  const isMobile = useMobile();
  const contentClass = () =>
    buildModalSurfaceClass({
      size: 'md',
      mobileSheet: true,
      scrollable: false,
    });
  const mobileContext = () => (isMobile() ? props.titleSuffix : undefined);

  return (
    <ModalShell open={props.open} onOpenChange={props.onOpenChange} contentClass={contentClass()}>
      <div class="modal-sheet-handle" aria-hidden="true" />
      <div class="flex items-center justify-end px-3 py-1">
        <div class="min-w-0 flex-1 pr-4">
          <Show when={mobileContext()}>
            {(context) => (
              <p class="m-0 font-mono text-[0.8125rem] leading-6 text-fg-tertiary">
                {context()}
              </p>
            )}
          </Show>
        </div>
        <button
          type="button"
          onClick={() => props.onOpenChange(false)}
          class="close-btn"
          aria-label="Close"
        />
      </div>
      <AuthPanel />
    </ModalShell>
  );
}

export default AuthModal;
