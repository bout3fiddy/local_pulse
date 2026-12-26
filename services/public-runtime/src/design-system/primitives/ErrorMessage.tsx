import { Show, type JSX } from 'solid-js';
import { cn } from '../lib/cn';

type ErrorColor = 'red' | 'magenta';
type ErrorVariant = 'inline' | 'banner';

interface ErrorMessageProps {
  message: string | null | undefined;
  variant?: ErrorVariant;
  color?: ErrorColor;
  class?: string;
}

const colorClasses: Record<ErrorColor, Record<ErrorVariant, string>> = {
  red: {
    inline: 'text-accent-red',
    banner: 'border-accent-red bg-accent-red/10 text-accent-red',
  },
  magenta: {
    inline: 'text-accent-red',
    banner: 'border-accent-red bg-accent-red/10 text-accent-red',
  },
};

function ErrorMessage(props: ErrorMessageProps): JSX.Element | null {
  const variant = () => props.variant ?? 'inline';
  const color = () => props.color ?? 'red';

  const classes = () =>
    cn(
      variant() === 'banner'
        ? 'border rounded-[var(--radius-xs)] p-3 font-sans text-base'
        : 'font-sans text-base',
      colorClasses[color()][variant()],
      props.class,
    );

  return (
    <Show when={props.message}>
      <div class={classes()}>{props.message}</div>
    </Show>
  );
}

export default ErrorMessage;
