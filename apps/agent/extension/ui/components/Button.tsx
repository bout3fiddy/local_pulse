import { type JSX, splitProps } from 'solid-js';

type ButtonVariant = 'primary' | 'ghost' | 'danger' | 'outline';
type ButtonSize = 'sm' | 'md' | 'lg';

type ButtonProps = JSX.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
  size?: ButtonSize;
  class?: string;
  children: JSX.Element;
};

const variantClasses: Record<ButtonVariant, string> = {
  primary: 'primary',
  ghost: 'ghost',
  danger: 'danger',
  outline: 'outline',
};

const sizeClasses: Record<ButtonSize, string> = {
  sm: 'sm',
  md: 'md',
  lg: 'lg',
};

function Button(props: ButtonProps): JSX.Element {
  const [local, rest] = splitProps(props, ['variant', 'size', 'class', 'children']);
  const variant = () => local.variant ?? 'primary';
  const size = () => local.size ?? 'md';

  const classes = () => {
    const base = 'button';
    const variantClass = variantClasses[variant()];
    const sizeClass = sizeClasses[size()];
    const custom = local.class ?? '';
    return `${base} ${variantClass} ${sizeClass} ${custom}`.trim();
  };

  return (
    <button {...rest} class={classes()}>
      {local.children}
    </button>
  );
}

export default Button;
