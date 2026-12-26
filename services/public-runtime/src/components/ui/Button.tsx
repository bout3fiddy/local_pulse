import { Show, type JSX, splitProps } from 'solid-js';
import { Button as SolidButton } from '@/design-system/primitives/Button';
import { cn } from '@/design-system/lib/cn';
import Spinner from '@/design-system/primitives/Spinner';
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
  // Primary: Warm brown outline pill, fills on hover (default for important actions)
  primary:
    'border border-action-primary text-action-primary rounded-full shadow-soft-sm hover:shadow-soft-md hover:bg-action-primary hover:text-bg-primary disabled:hover:bg-transparent disabled:hover:text-action-primary',
  // Secondary: Neutral outline pill, highlights on hover (for secondary actions)
  secondary:
    'border border-border text-fg-secondary rounded-full shadow-soft-sm hover:shadow-soft-md hover:border-action-primary hover:text-action-primary',
  // Ghost: Gray outline pill, darkens on hover (for cancel/dismiss)
  ghost:
    'border border-border text-fg-secondary rounded-full shadow-soft-sm hover:shadow-soft-md hover:border-fg-primary hover:text-fg-primary hover:bg-bg-secondary',
  // Text: No border, just text (for tertiary/skip actions)
  text: 'text-fg-tertiary hover:text-fg-primary hover:underline underline-offset-2',
  // Danger: Red outline pill, fills red on hover (for destructive actions)
  danger:
    'border border-accent-red text-accent-red rounded-full shadow-soft-sm hover:shadow-soft-md hover:bg-accent-red hover:text-bg-primary',
  // Warning: Warm brown outline pill (semantic warning actions)
  warning:
    'border border-action-primary text-action-primary rounded-full shadow-soft-sm hover:shadow-soft-md hover:bg-action-primary hover:text-bg-primary',
  // Action: Flat solid primary button
  action:
    'border border-transparent bg-action-primary text-action-primary-inverse rounded-sm hover:bg-action-primary-hover active:bg-action-primary-active',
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

  const classes = () =>
    cn(
      'inline-flex items-center justify-center gap-2 whitespace-nowrap font-mono font-bold uppercase tracking-wider transition-all duration-200 disabled:opacity-50 disabled:cursor-not-allowed',
      variantClasses[variant()],
      sizeClasses[size()],
      local.class,
    );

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
