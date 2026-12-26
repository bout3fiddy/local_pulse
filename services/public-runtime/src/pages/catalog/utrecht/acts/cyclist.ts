/** The cyclist crosses the whole street with the dog in the basket. */
import { createFigures } from '@/lib/ink/figures';
import { wrap } from '@/lib/ink/math';
import type { Stage } from '../stage';
import { OPENING } from '../timeline';
import type { Act } from './types';

const { atan2 } = Math;
const SPEED = 118;

const lapLength = ({ xl, xr, plan }: Stage) => xr - xl + plan.bikeGap;

/** Seconds between two crossings. The raincoat keeps time by it, so the bike never rides through a punchline. */
export const bikeLap = (stage: Stage) => lapLength(stage) / SPEED;

export const cyclist: Act = (pen, stage) => {
  const { at } = pen;
  const { plan: L, xl, road } = stage;
  const { cyclist } = createFigures(pen);

  const bikeX = (t: number) => xl - 180 + wrap(L.bike - xl + 180 + (t - OPENING) * SPEED, lapLength(stage));

  function draw(t: number) {
    const k = 0.86,
      d = t * SPEED,
      x = bikeX(t);
    pen.seed = 18000;
    const e = 36,
      ya = road(x - e),
      yb = road(x + e),
      a = atan2(yb - ya, e * 2);
    at(x, (ya + yb) / 2, () => cyclist(t, d / k, a, false), a, k);
  }

  return {
    signal(t, signals) {
      signals.bikeX = bikeX(t);
    },
    draw,
  };
};
