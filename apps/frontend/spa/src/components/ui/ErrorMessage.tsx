import { Show, type JSX } from 'solid-js';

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
    inline: 'text-accent-magenta',
    banner: 'border-accent-magenta bg-accent-magenta/10 text-accent-magenta',
  },
};

function ErrorMessage(props: ErrorMessageProps): JSX.Element | null {
  const variant = () => props.variant ?? 'inline';
  const color = () => props.color ?? 'red';

  const classes = () => {
    const colorClass = colorClasses[color()][variant()];
    const baseClass = variant() === 'banner' 
      ? 'border p-3 font-mono text-sm' 
      : 'font-mono text-sm';
    const custom = props.class ?? '';
    return `${baseClass} ${colorClass} ${custom}`.trim();
  };

  return (
    <Show when={props.message}>
      <div class={classes()}>{props.message}</div>
    </Show>
  );
}

export default ErrorMessage;
