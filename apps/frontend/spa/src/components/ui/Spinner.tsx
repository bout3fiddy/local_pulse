import type { JSX } from 'solid-js';

type SpinnerSize = 'sm' | 'md' | 'lg';

interface SpinnerProps {
  size?: SpinnerSize;
  class?: string;
}

const sizeClasses: Record<SpinnerSize, string> = {
  sm: 'size-4 border',
  md: 'size-8 border-2',
  lg: 'size-10 border-2',
};

function Spinner(props: SpinnerProps): JSX.Element {
  const size = () => props.size ?? 'md';

  const classes = () => {
    const base = 'border-fg-tertiary border-t-accent-primary rounded-full animate-spin';
    const sizeClass = sizeClasses[size()];
    const custom = props.class ?? '';
    return `${sizeClass} ${base} ${custom}`.trim();
  };

  return <div class={classes()} />;
}

export default Spinner;
