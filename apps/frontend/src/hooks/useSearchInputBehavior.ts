import { onMount } from 'solid-js';

interface UseSearchInputBehaviorOptions {
  onSubmit?: () => void;
  onEscape?: () => void;
  submitDisabled?: () => boolean;
  autoFocus?: boolean;
  selectOnFocus?: boolean;
}

interface UseSearchInputBehaviorResult {
  setInputRef: (el: HTMLInputElement) => void;
  handleKeyDown: (event: KeyboardEvent) => void;
}

export function useSearchInputBehavior(
  options: UseSearchInputBehaviorOptions
): UseSearchInputBehaviorResult {
  let inputRef: HTMLInputElement | undefined;

  const focusInput = () => {
    if (!inputRef) return;
    inputRef.focus();
    if (options.selectOnFocus) {
      inputRef.select();
    }
  };

  onMount(() => {
    if (!options.autoFocus) return;
    if (typeof queueMicrotask === 'function') {
      queueMicrotask(() => focusInput());
      return;
    }
    setTimeout(() => focusInput(), 0);
  });

  const handleKeyDown = (event: KeyboardEvent) => {
    if (
      event.key === 'Enter' &&
      options.onSubmit &&
      !(options.submitDisabled?.() ?? false)
    ) {
      event.preventDefault();
      options.onSubmit();
      return;
    }

    if (event.key === 'Escape' && options.onEscape) {
      event.preventDefault();
      options.onEscape();
    }
  };

  return {
    setInputRef: (el: HTMLInputElement) => {
      inputRef = el;
    },
    handleKeyDown,
  };
}
