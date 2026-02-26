import { Show } from 'solid-js';
import AuthPanel from '@/components/AuthPanel';
import ModalShell from '@/components/ui/ModalShell';
import { buildModalSurfaceClass } from '@/components/ui/modalPrimitives';

interface AuthModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  variant?: 'full' | 'compact';
  title?: string;
  titleSuffix?: string;
  description?: string;
}

function AuthModal(props: AuthModalProps) {
  const contentClass = () =>
    buildModalSurfaceClass({
      size: 'md',
      mobileSheet: true,
      scrollable: false,
    });
  const title = () => props.title ?? 'Sign in';

  return (
    <ModalShell open={props.open} onOpenChange={props.onOpenChange} contentClass={contentClass()}>
      <div class="modal-sheet-handle" aria-hidden="true" />
      <div class="flex items-center justify-between mb-4">
        <h2 class="font-mono text-sm font-bold uppercase tracking-wider text-accent-blue">
          {title()}
          <Show when={props.titleSuffix}>
            <span class="ml-2 font-normal normal-case text-fg-secondary">{props.titleSuffix}</span>
          </Show>
        </h2>
        <button
          type="button"
          onClick={() => props.onOpenChange(false)}
          class="close-btn"
          aria-label="Close"
        />
      </div>
      <Show when={props.description}>
        <p class="px-5 pb-2 font-mono text-xs text-fg-tertiary">
          {props.description}
        </p>
      </Show>
      <AuthPanel variant={props.variant} />
    </ModalShell>
  );
}

export default AuthModal;
