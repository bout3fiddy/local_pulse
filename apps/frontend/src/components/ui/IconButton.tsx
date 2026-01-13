import { type JSX, splitProps } from 'solid-js';

type IconButtonVariant = 'floating' | 'ghost' | 'outline';
type IconButtonSize = 'sm' | 'md' | 'lg';

type IconButtonProps = JSX.ButtonHTMLAttributes<HTMLButtonElement> & {
  label: string;
  variant?: IconButtonVariant;
  size?: IconButtonSize;
  class?: string;
  children: JSX.Element;
};

const variantClasses: Record<IconButtonVariant, string> = {
  floating:
    'rounded-full border-none bg-white text-fg-primary shadow-[0_2px_6px_rgba(0,0,0,0.15)] hover:bg-white hover:shadow-[0_3px_10px_rgba(0,0,0,0.2)] disabled:opacity-100 disabled:cursor-pointer',
  ghost:
    'rounded-full border border-transparent bg-transparent text-fg-secondary hover:text-fg-primary hover:bg-bg-secondary',
  outline:
    'rounded-full border border-border bg-bg-primary text-fg-primary hover:border-accent-blue hover:text-accent-blue',
};

const sizeClasses: Record<IconButtonSize, string> = {
  sm: 'w-8 h-8',
  md: 'w-10 h-10',
  lg: 'w-12 h-12',
};

function IconButton(props: IconButtonProps): JSX.Element {
  const [local, rest] = splitProps(props, [
    'label',
    'variant',
    'size',
    'disabled',
    'type',
    'onClick',
    'class',
    'children',
  ]);

  const variant = () => local.variant ?? 'floating';
  const size = () => local.size ?? 'md';

  const classes = () => {
    const base =
      'inline-flex items-center justify-center transition-all duration-200 focus:outline-none focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--color-focus-ring)] focus-visible:outline-offset-2 disabled:cursor-not-allowed';
    const variantClass = variantClasses[variant()];
    const sizeClass = sizeClasses[size()];
    const custom = local.class ?? '';
    return `${base} ${variantClass} ${sizeClass} ${custom}`.trim();
  };

  return (
    <button
      {...(rest as JSX.ButtonHTMLAttributes<HTMLButtonElement>)}
      type={local.type ?? 'button'}
      aria-label={local.label}
      title={rest.title ?? local.label}
      disabled={local.disabled}
      onClick={local.onClick}
      class={classes()}
    >
      {local.children}
    </button>
  );
}

export default IconButton;
