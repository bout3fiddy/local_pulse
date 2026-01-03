import { For, Switch, Match } from 'solid-js';
import { useToasts, removeToast, type ToastType } from '@stores/toast';

const typeStyles: Record<ToastType, { border: string; icon: string; bg: string }> = {
  success: {
    border: 'border-accent-green',
    icon: 'text-accent-green',
    bg: 'bg-accent-green/10',
  },
  error: {
    border: 'border-accent-red',
    icon: 'text-accent-red',
    bg: 'bg-accent-red/10',
  },
  warning: {
    border: 'border-accent-gold',
    icon: 'text-accent-gold',
    bg: 'bg-accent-gold/10',
  },
  info: {
    border: 'border-accent-blue-green',
    icon: 'text-accent-blue-green',
    bg: 'bg-accent-blue-green/10',
  },
};

function ToastIcon(props: { type: ToastType }) {
  return (
    <Switch>
      <Match when={props.type === 'success'}>
        <svg class="size-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7" />
        </svg>
      </Match>
      <Match when={props.type === 'error'}>
        <svg class="size-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
        </svg>
      </Match>
      <Match when={props.type === 'warning'}>
        <svg class="size-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
        </svg>
      </Match>
      <Match when={props.type === 'info'}>
        <svg class="size-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
        </svg>
      </Match>
    </Switch>
  );
}

function ToastContainer() {
  const toasts = useToasts();

  return (
    <div class="fixed bottom-4 right-4 flex flex-col gap-2 max-w-sm w-full pointer-events-none" style={{ "z-index": "var(--z-toast)" }}>
      <For each={toasts()}>
        {(toast) => {
          const styles = typeStyles[toast.type];
          return (
            <div
              class={`pointer-events-auto border ${styles.border} ${styles.bg} bg-bg-primary p-4 rounded shadow-soft-md animate-slide-in-right`}
            >
              <div class="flex items-start gap-3">
                <div class={`flex-shrink-0 ${styles.icon}`}>
                  <ToastIcon type={toast.type} />
                </div>
                <p class="flex-1 font-mono text-sm text-fg-primary">
                  {toast.message}
                </p>
                <button
                  type="button"
                  onClick={() => removeToast(toast.id)}
                  class="flex-shrink-0 text-fg-tertiary hover:text-fg-primary transition-colors"
                >
                  <svg class="size-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              </div>
            </div>
          );
        }}
      </For>
    </div>
  );
}

export default ToastContainer;
