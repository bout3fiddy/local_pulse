import { Show, type JSX, splitProps, createUniqueId } from 'solid-js';
import { Input as SolidInput } from '@/design-system/primitives/Input';

type InputProps = JSX.InputHTMLAttributes<HTMLInputElement> & {
  label?: string;
  hint?: string;
  error?: string;
};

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

  const generatedId = createUniqueId();
  const inputId = () => local.id ?? generatedId;
  const hasError = () => !!local.error;

  const inputClasses = () => {
    const base =
      'w-full px-4 py-3 font-sans text-base bg-bg-primary border rounded-[var(--radius-xs)] text-fg-primary placeholder:text-fg-placeholder focus:outline-none focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--color-focus-ring)] focus-visible:outline-offset-2 transition-colors';
    const borderClass = hasError()
      ? 'border-accent-red focus:border-accent-red'
      : 'border-input-border focus:border-hero-bg';
    const custom = local.class ?? '';
    return `${base} ${borderClass} ${custom}`.trim();
  };

  return (
    <div class="w-full">
      <Show when={local.label}>
        <label
          for={inputId()}
          class="block font-sans text-base font-semibold text-fg-primary mb-2"
        >
          {local.label}
          <Show when={local.required}>
            <span class="text-accent-red ml-1">*</span>
          </Show>
        </label>
      </Show>

      <SolidInput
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
        <p class="mt-2 font-sans text-md text-fg-muted-warm">{local.hint}</p>
      </Show>

      <Show when={hasError()}>
        <p class="field-error-hint">{local.error}</p>
      </Show>
    </div>
  );
}

export default Input;
