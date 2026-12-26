/** How the cat and the duckling in the footer take to being touched. */
import { clamp, ease } from '@/lib/ink/math';

/** The cat goes on purring for a while after the hand has left. */
const AFTERGLOW = 1.3;
const DIVE = 1.9;

interface CanalMoods {
  /** 0..1, how much the cat is enjoying this. */
  bliss: number;
  /** 0..1, how far the duckling has tipped over. */
  dive: number;
  /** Seconds since each splash: going in, and coming back up. */
  splashes: [number, number];
}

export function createCanalMoods() {
  let last = 0;
  let bliss = 0;
  let petted = -Infinity;
  let dived = -Infinity;
  let touching = false;

  /** Call once per drawing, with what the pointer is on. */
  return (t: number, onCat: boolean, onDuckling: boolean): CanalMoods => {
    if (onCat) petted = t;
    // One dive per touch: a pointer left lying there does not keep it under.
    if (onDuckling && !touching && t - dived > DIVE) dived = t;
    touching = onDuckling;

    const target = t - petted < AFTERGLOW ? 1 : 0;
    // The first drawing, and one after a long time off screen, may not jump.
    bliss += (target - bliss) * (1 - Math.exp(-6 * clamp(t - last, 0, 0.1)));
    if (bliss < 0.01 && !target) bliss = 0;
    last = t;

    const s = t - dived;
    return {
      bliss,
      dive: ease(s / 0.3) * (1 - ease((s - 1.35) / 0.4)),
      splashes: [s - 0.12, s - 1.4],
    };
  };
}
