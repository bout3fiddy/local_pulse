import { useInk } from '@/lib/ink/useInk';
import { WATER_DEPTH, pour, ripples } from '@/lib/ink/water';

/** Hand-inked edge of a full-width ink band. Place inside the positioned band it belongs to. */
export default function InkTide(props: { edge: 'top' | 'bottom' }) {
  let canvas!: HTMLCanvasElement;
  useInk(
    () => canvas,
    (pen, width, height) => {
      // The lower edge is the same drawing upside down, with waves of its own.
      const below = props.edge === 'bottom';
      const seed = below ? 400 : 200;
      const y = height - WATER_DEPTH;
      const edge = () => {
        ripples(pen, width, y, seed);
        pour(pen, width, height, y, seed);
      };
      if (below) pen.at(0, height, edge, 0, 1, -1);
      else edge();
    },
    { still: true, onBand: true, bite: 0 },
  );
  return <canvas ref={canvas} class={`ink-tide ink-tide--${props.edge}`} aria-hidden="true" />;
}
