import type { JSX } from 'solid-js';
import { cn } from '../../lib/solidui-utils';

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

  const classes = () =>
    cn(
      sizeClasses[size()],
      'border-fg-tertiary border-t-accent-primary rounded-full animate-spin',
      props.class,
    );

  return <div class={classes()} />;
}

export default Spinner;
