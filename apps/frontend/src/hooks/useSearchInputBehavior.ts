import { onMount } from 'solid-js';

interface UseSearchInputBehaviorOptions {
  onSubmit?: () => (() => void) | undefined;
  onEscape?: () => (() => void) | undefined;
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
    const onSubmit = options.onSubmit?.();
    if (
      event.key === 'Enter' &&
      onSubmit &&
      !(options.submitDisabled?.() ?? false)
    ) {
      event.preventDefault();
      onSubmit();
      return;
    }

    const onEscape = options.onEscape?.();
    if (event.key === 'Escape' && onEscape) {
      event.preventDefault();
      onEscape();
    }
  };

  return {
    setInputRef: (el: HTMLInputElement) => {
      inputRef = el;
    },
    handleKeyDown,
  };
}
