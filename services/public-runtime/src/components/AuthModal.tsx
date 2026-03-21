import { Show } from 'solid-js';
import AuthPanel from '@/components/AuthPanel';
import { useMobile } from '@/hooks/useMobile';
import ModalShell from '@/components/ui/ModalShell';
import { buildModalSurfaceClass } from '@/components/ui/modalPrimitives';

interface AuthModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title?: string;
  titleSuffix?: string;
  description?: string;
}

function AuthModal(props: AuthModalProps) {
  const isMobile = useMobile();
  const contentClass = () =>
    buildModalSurfaceClass({
      size: 'md',
      mobileSheet: true,
      scrollable: false,
    });
  const title = () => props.title ?? 'Sign in';
  const mobileContext = () => (isMobile() ? props.titleSuffix : undefined);

  return (
    <ModalShell open={props.open} onOpenChange={props.onOpenChange} contentClass={contentClass()}>
      <div class="modal-sheet-handle" aria-hidden="true" />
      <div class="flex items-center justify-between px-5 py-4">
        <div class="min-w-0 flex-1 pr-4">
          <Show
            when={!isMobile()}
            fallback={(
              <Show when={mobileContext()}>
                {(context) => (
                  <p class="m-0 font-mono text-[0.8125rem] leading-6 text-fg-tertiary">
                    {context()}
                  </p>
                )}
              </Show>
            )}
          >
            <h2 class="modal-section-title">
              {title()}
              <Show when={props.titleSuffix}>
                <span class="ml-2 font-normal normal-case text-fg-secondary">
                  {props.titleSuffix}
                </span>
              </Show>
            </h2>
          </Show>
        </div>
        <button
          type="button"
          onClick={() => props.onOpenChange(false)}
          class="close-btn"
          aria-label="Close"
        />
      </div>
      <Show when={props.description}>
        <p class="modal-subtitle">
          {props.description}
        </p>
      </Show>
      <AuthPanel />
    </ModalShell>
  );
}

export default AuthModal;
