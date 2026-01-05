import { Show, type JSX, splitProps, createUniqueId } from 'solid-js';

interface InputProps {
  id?: string;
  type?: 'text' | 'email' | 'password' | 'url' | 'number' | 'tel';
  value?: string;
  placeholder?: string;
  disabled?: boolean;
  required?: boolean;
  label?: string;
  hint?: string;
  error?: string;
  onInput?: (e: InputEvent) => void;
  onChange?: (e: Event) => void;
  onBlur?: (e: FocusEvent) => void;
  onFocus?: (e: FocusEvent) => void;
  onKeyDown?: (e: KeyboardEvent) => void;
  onClick?: (e: MouseEvent) => void;
  class?: string;
}

function Input(props: InputProps): JSX.Element {
  const [local, rest] = splitProps(props, [
    'id',
    'type',
    'value',
    'placeholder',
    'disabled',
    'required',
    'label',
    'hint',
    'error',
    'onInput',
    'onChange',
    'onBlur',
    'onFocus',
    'onKeyDown',
    'onClick',
    'class',
  ]);

  const inputId = () => local.id ?? createUniqueId();
  const hasError = () => !!local.error;

  const inputClasses = () => {
    const base = 'w-full px-4 py-3 font-mono text-sm bg-bg-secondary border rounded text-fg-primary placeholder:text-fg-tertiary focus:outline-none transition-colors';
    const borderClass = hasError() ? 'border-accent-red focus:border-accent-red' : 'border-border focus:border-accent-gold';
    const custom = local.class ?? '';
    return `${base} ${borderClass} ${custom}`.trim();
  };

  return (
    <div class="w-full">
      <Show when={local.label}>
        <label
          for={inputId()}
          class="block font-mono text-sm font-bold uppercase tracking-wider text-fg-primary mb-2"
        >
          {local.label}
          <Show when={local.required}>
            <span class="text-accent-red ml-1">*</span>
          </Show>
        </label>
      </Show>

      <input
        id={inputId()}
        type={local.type ?? 'text'}
        value={local.value ?? ''}
        placeholder={local.placeholder}
        disabled={local.disabled}
        required={local.required}
        onInput={local.onInput}
        onChange={local.onChange}
        onBlur={local.onBlur}
        onFocus={local.onFocus}
        onKeyDown={local.onKeyDown}
        onClick={local.onClick}
        class={inputClasses()}
        {...rest}
      />

      <Show when={local.hint && !hasError()}>
        <p class="mt-3 font-mono text-xs text-fg-tertiary">{local.hint}</p>
      </Show>

      <Show when={hasError()}>
        <p class="mt-1 font-mono text-xs text-accent-red">{local.error}</p>
      </Show>
    </div>
  );
}

export default Input;
