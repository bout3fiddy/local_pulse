import type { JSX } from 'solid-js';
import { cn } from '../../lib/solidui-utils';

type SkeletonRounded = 'none' | 'sm' | 'md' | 'lg' | 'full';

interface SkeletonProps {
  width?: string;
  height?: string;
  rounded?: SkeletonRounded;
  class?: string;
}

const roundedClasses: Record<SkeletonRounded, string> = {
  none: 'rounded-none',
  sm: 'rounded-sm',
  md: 'rounded',
  lg: 'rounded-lg',
  full: 'rounded-full',
};

function Skeleton(props: SkeletonProps): JSX.Element {
  const width = () => props.width ?? 'w-full';
  const height = () => props.height ?? 'h-4';
  const rounded = () => props.rounded ?? 'md';

  const classes = () =>
    cn(
      width(),
      height(),
      'bg-bg-tertiary animate-pulse',
      roundedClasses[rounded()],
      props.class,
    );

  return <div class={classes()} />;
}

export default Skeleton;
