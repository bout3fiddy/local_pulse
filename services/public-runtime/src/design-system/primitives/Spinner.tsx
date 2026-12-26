import type { JSX } from 'solid-js';
import { duckling } from '@/lib/ink/critters';
import { useInk } from '@/lib/ink/useInk';
import { cn } from '../lib/cn';

type SpinnerSize = 'sm' | 'md' | 'lg';

interface SpinnerProps {
  size?: SpinnerSize;
  class?: string;
}

const sizeClasses: Record<SpinnerSize, string> = {
  sm: 'size-5',
  md: 'size-10',
  lg: 'size-12',
};

/** The room a bobbing duckling needs, in drawing units. */
const POND = 50;

/** A duckling that bobs until the wait is over. It sits still under reduced motion. */
function Spinner(props: SpinnerProps): JSX.Element {
  let canvas!: HTMLCanvasElement;
  useInk(
    () => canvas,
    (pen, width, _height, t) => {
      const scale = width / POND;
      pen.heft = 1.3;
      pen.seed = 101600;
      pen.at(22 * scale, 37 * scale, () => duckling(pen, t, 0), 0, scale);
    },
    { bite: 0 },
  );
  return (
    <canvas ref={canvas} class={cn('block shrink-0', sizeClasses[props.size ?? 'md'], props.class)} aria-hidden="true" />
  );
}

export default Spinner;
