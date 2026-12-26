/** The two animals that wander beyond the hero: they also live in the footer. */
import { clamp, ease } from './math';
import { PUPIL } from './palette';
import { oval, type Pen } from './pen';

const { sin, max } = Math;

/** `i` is its place in the line: 1 dives, 2 is singing. */
export function duckling(pen: Pen, t: number, i: number) {
  const { ink, shape, dot, at, palette: C } = pen;
  const dive = i === 1 ? ease(clamp(sin(t * 0.8) * 5 - 3.6)) : 0;
  at(
    0,
    sin(t * 4 + i * 1.3) * 1.9,
    () => {
      shape([[-15, -10], [-9, -7], [0, -9], [7, -9], [10, 1], [2, 5], [-9, 4]], 1.9, C.yel, { dx: 1, dy: 1, k: 1 });
      ink([[-6, -4], [-1, -1], [4, -4]], 1.3, { c: PUPIL });
      shape(oval(9, -15, 7.4, 7, 8), 1.9, C.yel, { dx: 1, dy: 0, k: 1 });
      dot(11, -17, 1.7, PUPIL);
      const q = i === 2 ? max(0, sin(t * 7)) * 3 : 0;
      shape([[15, -17], [25, -15 - q], [16, -12]], 1.4, C.coral, { dx: 0, dy: 0 });
      if (q > 1)
        ink([[16, -12], [23, -10 + q]], 1.7, { c: C.coral });
      ink([[8, -22], [6, -28], [10, -30]], 1.4);
      if (i === 2)
        ink([[4, -9], [9, -7], [14, -9]], 3.2, { c: C.coral });
    },
    sin(t * 4 + i) * 0.08 + dive * 1.5,
  );
  ink([[-19, 4], [-6, 6.5], [6, 4], [19, 6]], 1.6, { c: C.teal });
}

/** Origin on the rail, facing left. `paw` 0..1 swats, `look` tilts the head. */
export function cat(pen: Pen, t: number, paw: number, look: number) {
  const { ink, blot, dot, at, palette: C } = pen;
  at(
    0,
    0,
    () => {
      const s = sin(t * 1.7) * 7;
      ink([[-11, -4], [-20, 9], [-15, 25], [-23 - s * 0.4, 33], [-31 - s, 26]], 5, { blunt: true, j: 0.5 });
      blot([[-15, 0], [-17, -13], [-9, -29], [5, -33], [11, -20], [10, 0]]);
      if (paw > 0.02)
        ink(
          [[6, -22], [16, -26 - paw * 6], [25 + paw * 7, -31 - paw * 15 + sin(t * 26) * 5]],
          6.6,
          { blunt: true, j: 0.4 },
        );
      else
        ink([[8, -18], [11, -8], [10, 0]], 6, { blunt: true, j: 0.4 });
      at(
        5,
        -37,
        () => {
          blot([[-14, 0], [-14, -9], [-14, -21], [-6, -13], [5, -13], [13, -21], [14, -8], [12, 5], [0, 9], [-11, 6]]);
          const c = C.paper;
          if (paw > 0.3) {
            [-4, 7].forEach((x) => {
              dot(x, -3, 3.3, C.yel);
              dot(x + 1, -4, 1.3, c);
            });
          } else {
            ink([[-8, -3], [-4, -1], [0, -3]], 1.7, { c, j: 0.2 });
            ink([[5, -3], [8, -1], [12, -3]], 1.7, { c, j: 0.2 });
          }
          ink([[-4, 1], [0, 5], [5, 4], [9, 5], [13, 0]], 1.4, { c, j: 0.2 });
          dot(4.5, 1, 1.5, C.coral);
          [-1, 1].forEach((q) =>
            [0, 1].forEach((i) =>
              ink([[4 + q * 11, 1 + i * 3], [4 + q * 22, -1 + i * 5]], 0.9, { a: 0.8 }),
            ),
          );
        },
        look,
      );
    },
    0,
    -1,
    1,
  );
}
