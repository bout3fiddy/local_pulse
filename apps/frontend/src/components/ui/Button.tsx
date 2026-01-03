import { Show, type JSX, splitProps } from 'solid-js';
import Spinner from './Spinner';

type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger' | 'warning' | 'action' | 'text';
type ButtonSize = 'sm' | 'md' | 'lg';

interface ButtonProps {
  variant?: ButtonVariant;
  size?: ButtonSize;
  disabled?: boolean;
  loading?: boolean;
  type?: 'button' | 'submit' | 'reset';
  onClick?: (e: MouseEvent) => void;
  children: JSX.Element;
  class?: string;
}

const variantClasses: Record<ButtonVariant, string> = {
  // Primary: Gold outline, fills on hover (default for important actions)
  primary: 'border border-accent-gold text-accent-gold rounded shadow-soft-sm hover:shadow-soft-md hover:bg-accent-gold hover:text-bg-primary disabled:hover:bg-transparent disabled:hover:text-accent-gold',
  // Secondary: Gray outline, highlights gold on hover (for secondary actions)
  secondary: 'border border-border text-fg-secondary rounded shadow-soft-sm hover:shadow-soft-md hover:border-accent-gold hover:text-accent-gold',
  // Ghost: Gray outline, darkens on hover (for cancel/dismiss)
  ghost: 'border border-border text-fg-secondary rounded shadow-soft-sm hover:shadow-soft-md hover:border-fg-primary hover:text-fg-primary hover:bg-bg-secondary',
  // Text: No border, just text (for tertiary/skip actions)
  text: 'text-fg-tertiary hover:text-fg-primary hover:underline underline-offset-2',
  // Danger: Red outline, fills red on hover (for destructive actions)
  danger: 'border border-accent-red text-accent-red rounded shadow-soft-sm hover:shadow-soft-md hover:bg-accent-red hover:text-bg-primary',
  // Warning: Gold outline, fills gold on hover (same visual as primary, semantic difference)
  warning: 'border border-accent-gold text-accent-gold rounded shadow-soft-sm hover:shadow-soft-md hover:bg-accent-gold hover:text-bg-primary',
  // Action: Solid blue fill (for hero CTAs like "Publish", "Sign In")
  action: 'bg-[var(--color-action-primary)] text-white border-none rounded shadow-soft-sm hover:shadow-soft-md hover:bg-[var(--color-action-primary-hover)] disabled:hover:bg-[var(--color-action-primary)]',
};

const sizeClasses: Record<ButtonSize, string> = {
  sm: 'px-3 py-1.5 text-xs',
  md: 'px-4 py-2 text-sm',
  lg: 'px-6 py-3 text-base',
};

function Button(props: ButtonProps): JSX.Element {
  const [local, rest] = splitProps(props, [
    'variant',
    'size',
    'disabled',
    'loading',
    'type',
    'onClick',
    'children',
    'class',
  ]);

  const variant = () => local.variant ?? 'primary';
  const size = () => local.size ?? 'md';
  const isDisabled = () => local.disabled || local.loading;

  const classes = () => {
    const base = 'inline-flex items-center justify-center gap-2 font-mono font-bold uppercase tracking-wider transition-all duration-200 focus:outline-none focus-visible:outline-none disabled:opacity-50 disabled:cursor-not-allowed';
    const variantClass = variantClasses[variant()];
    const sizeClass = sizeClasses[size()];
    const custom = local.class ?? '';
    return `${base} ${variantClass} ${sizeClass} ${custom}`.trim();
  };

  return (
    <button
      type={local.type ?? 'button'}
      disabled={isDisabled()}
      onClick={local.onClick}
      class={classes()}
      {...rest}
    >
      <Show when={local.loading}>
        <Spinner size="sm" class="border-current border-t-transparent" />
      </Show>
      {local.children}
    </button>
  );
}

export default Button;
