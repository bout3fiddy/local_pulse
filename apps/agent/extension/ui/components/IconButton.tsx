import { type JSX, splitProps } from 'solid-js';

type IconButtonVariant = 'ghost' | 'outline' | 'solid';
type IconButtonSize = 'sm' | 'md' | 'lg';

type IconButtonProps = JSX.ButtonHTMLAttributes<HTMLButtonElement> & {
  label: string;
  variant?: IconButtonVariant;
  size?: IconButtonSize;
  class?: string;
  children: JSX.Element;
};

const variantClasses: Record<IconButtonVariant, string> = {
  ghost: 'ghost',
  outline: 'outline',
  solid: 'solid',
};

const sizeClasses: Record<IconButtonSize, string> = {
  sm: 'sm',
  md: 'md',
  lg: 'lg',
};

function IconButton(props: IconButtonProps): JSX.Element {
  const [local, rest] = splitProps(props, ['label', 'variant', 'size', 'class', 'children']);
  const variant = () => local.variant ?? 'ghost';
  const size = () => local.size ?? 'md';

  const classes = () => {
    const base = 'icon-button';
    const variantClass = variantClasses[variant()];
    const sizeClass = sizeClasses[size()];
    const custom = local.class ?? '';
    return `${base} ${variantClass} ${sizeClass} ${custom}`.trim();
  };

  return (
    <button
      {...rest}
      class={classes()}
      aria-label={local.label}
      title={rest.title ?? local.label}
    >
      {local.children}
    </button>
  );
}

export default IconButton;
