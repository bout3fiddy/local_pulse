import { For, Switch, Match } from 'solid-js';
import { useToasts, removeToast } from '@/stores/toast';
import { resolveToastVariantMeta, variantFromToastType, type ToastTone } from '@/lib/toast/variants';

function ToastIcon(props: { tone: ToastTone }) {
  return (
    <Switch>
      <Match when={props.tone === 'success'}>
        <svg class="size-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7" />
        </svg>
      </Match>
      <Match when={props.tone === 'error'}>
        <svg class="size-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
        </svg>
      </Match>
      <Match when={props.tone === 'warning'}>
        <svg class="size-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
        </svg>
      </Match>
      <Match when={props.tone === 'info'}>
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
    <div class="toast-stack">
      <For each={toasts()}>
        {(toast) => {
          const variant = resolveToastVariantMeta(variantFromToastType(toast.type));

          return (
            <div
              class="toast"
              data-variant={variant.dataVariant}
            >
              <div class="flex items-start gap-3">
                <div class="toast-icon flex-shrink-0">
                  <ToastIcon tone={variant.tone} />
                </div>
                <p class="toast-message flex-1">
                  {toast.message}
                </p>
                <button
                  type="button"
                  onClick={() => removeToast(toast.id)}
                  class="toast-close flex-shrink-0"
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
