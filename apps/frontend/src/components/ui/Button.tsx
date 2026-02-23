import { Show, type JSX, splitProps } from 'solid-js';
import { Button as SolidButton } from '@design-system/components/solidui/button';
import Spinner from './Spinner';
import { FLOATING_ICON_BUTTON_CLASS } from './buttonStyles';

type ButtonVariant =
  | 'primary'
  | 'secondary'
  | 'ghost'
  | 'danger'
  | 'warning'
  | 'action'
  | 'text'
  | 'icon';
type ButtonSize = 'sm' | 'md' | 'lg' | 'icon' | 'icon-sm';

type ButtonBaseProps = {
  as?: 'button' | 'a';
  variant?: ButtonVariant;
  size?: ButtonSize;
  disabled?: boolean;
  loading?: boolean;
  type?: 'button' | 'submit' | 'reset';
  children: JSX.Element;
  class?: string;
};

type ButtonAsButtonProps = ButtonBaseProps &
  JSX.ButtonHTMLAttributes<HTMLButtonElement> & { as?: 'button' };

type ButtonAsAnchorProps = ButtonBaseProps &
  Omit<JSX.AnchorHTMLAttributes<HTMLAnchorElement>, 'type'> & { as: 'a' };

type ButtonProps = ButtonAsButtonProps | ButtonAsAnchorProps;

const variantClasses: Record<ButtonVariant, string> = {
  // Primary: Emphasized outline, fills on hover (default for important actions)
  primary:
    'border border-accent-blue text-accent-blue rounded shadow-soft-sm hover:shadow-soft-md hover:bg-accent-blue hover:text-bg-primary disabled:hover:bg-transparent disabled:hover:text-accent-blue',
  // Secondary: Neutral outline, highlights on hover (for secondary actions)
  secondary:
    'border border-border text-fg-secondary rounded shadow-soft-sm hover:shadow-soft-md hover:border-accent-blue hover:text-accent-blue',
  // Ghost: Gray outline, darkens on hover (for cancel/dismiss)
  ghost:
    'border border-border text-fg-secondary rounded shadow-soft-sm hover:shadow-soft-md hover:border-fg-primary hover:text-fg-primary hover:bg-bg-secondary',
  // Text: No border, just text (for tertiary/skip actions)
  text: 'text-fg-tertiary hover:text-fg-primary hover:underline underline-offset-2',
  // Danger: Red outline, fills red on hover (for destructive actions)
  danger:
    'border border-accent-red text-accent-red rounded shadow-soft-sm hover:shadow-soft-md hover:bg-accent-red hover:text-bg-primary',
  // Warning: Uses primary action styling (semantic warning)
  warning:
    'border border-accent-blue text-accent-blue rounded shadow-soft-sm hover:shadow-soft-md hover:bg-accent-blue hover:text-bg-primary',
  // Action: Solid blue fill (for hero CTAs like "Publish", "Sign In")
  action:
    'bg-[var(--color-action-primary)] text-white border-none rounded shadow-soft-sm hover:shadow-soft-md hover:bg-[var(--color-action-primary-hover)] disabled:hover:bg-[var(--color-action-primary)]',
  // Icon: Circular icon button (used for like/overlay actions)
  icon: FLOATING_ICON_BUTTON_CLASS,
};

const sizeClasses: Record<ButtonSize, string> = {
  sm: 'px-3 py-1.5 text-xs',
  md: 'px-4 py-2 text-sm',
  lg: 'px-6 py-3 text-base',
  icon: 'w-10 h-10 p-0 min-w-0',
  'icon-sm': 'w-8 h-8 p-0 min-w-0',
};

function Button(props: ButtonProps): JSX.Element {
  const [local, rest] = splitProps(props, [
    'as',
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
    // Keep legacy visual language while delegating the primitive behavior to solidui/Button.
    const base =
      'inline-flex items-center justify-center gap-2 whitespace-nowrap font-mono font-bold uppercase tracking-wider transition-all duration-200 disabled:opacity-50 disabled:cursor-not-allowed';
    const variantClass = variantClasses[variant()];
    const sizeClass = sizeClasses[size()];
    const custom = local.class ?? '';
    return `${base} ${variantClass} ${sizeClass} ${custom}`.trim();
  };

  const content = (
    <>
      <Show when={local.loading}>
        <Spinner size="sm" class="border-current border-t-transparent" />
      </Show>
      {local.children}
    </>
  );

  if (local.as === 'a') {
    return (
      <a
        {...(rest as JSX.AnchorHTMLAttributes<HTMLAnchorElement>)}
        onClick={local.onClick as JSX.EventHandlerUnion<HTMLAnchorElement, MouseEvent> | undefined}
        class={classes()}
        aria-disabled={isDisabled() ? 'true' : undefined}
      >
        {content}
      </a>
    );
  }

  return (
    <SolidButton
      {...(rest as JSX.ButtonHTMLAttributes<HTMLButtonElement>)}
      type={local.type ?? 'button'}
      disabled={isDisabled()}
      onClick={local.onClick as JSX.EventHandlerUnion<HTMLButtonElement, MouseEvent> | undefined}
      class={classes()}
      variant="unstyled"
      size="unstyled"
    >
      {content}
    </SolidButton>
  );
}

export default Button;
