/**
 * Live distant shenanigans glimpsed through the bridge arch: a teetering wharf waiter
 * balancing a towering stack of cups, a tiny accordion-and-balloon boat gliding through
 * the far canal, and somebody waving from the glowing upstairs gable window.
 */
import { ease, lerp, wrap } from '@/lib/ink/math';
import { EYE, PUPIL } from '@/lib/ink/palette';
import { oval, type Point } from '@/lib/ink/pen';
import type { Act } from './types';

const { sin, cos, abs, PI } = Math;

export const underBridge: Act = (pen, stage) => {
  const { g, ink, shape, blot, dot, trace, at, palette: C } = pen;
  const { plan: L, anchors } = stage;
  if (!L.bridge) return { draw() {} };

  const { b0, b1, gy } = L;
  const WY = anchors.wharfY;
  const m = (b0 + b1) / 2;
  const hw = (b1 - b0) * 0.34;
  const top = gy - L.rise + 36;
  const bot = WY + 18;
  const farQuayY = bot - 34;
  const farWaterY = bot - 18;

  // Clip to the inner arch opening so distant characters emerge from behind the brick vault
  const innerArch = Array.from({ length: 17 }, (_, i): Point => {
    const a = PI + (i / 16) * PI;
    return [m + 18 + cos(a) * (hw - 20), bot + sin(a) * (bot - top - 24)];
  });

  return {
    draw(t) {
      g.save();
      trace(innerArch);
      g.clip();

      const depthAlpha = C.light ? 0.78 : 0.84;

      // 1) Somebody waving cheerfully from the glowing upstairs gable window
      pen.seed = 42100;
      const winX = m - 28;
      const winY = farQuayY - 40;
      const wave = sin(t * 7.5) * 4;
      pen.alpha = depthAlpha;
      // Tiny head & shoulders inside window frame
      dot(winX - 1, winY - 8, 3.2, C.ink);
      ink([[winX - 4, winY], [winX - 1, winY - 5], [winX + 2, winY]], 2.2, { c: C.ink });
      // Waving arm popping out the right side of the window
      ink([[winX + 1, winY - 4], [winX + 6, winY - 8 + wave * 0.5], [winX + 9, winY - 12 + wave]], 1.4, {
        c: C.ink,
      });

      // 2) Teetering café waiter scurrying along the far quay with a towering stack of cups
      pen.seed = 42200;
      const wLoop = wrap(t, 11);
      const goRight = wLoop < 5.5;
      const wu = goRight ? wLoop / 5.5 : (wLoop - 5.5) / 5.5;
      const waiterX = goRight ? lerp(m - 58, m + 16, ease(wu)) : lerp(m + 16, m - 58, ease(wu));
      const waiterY = farQuayY - 12;
      const wobble = sin(t * 6.5) * 0.28;
      const panicHop = abs(sin(t * 11)) * 2.2;
      const face = goRight ? 1 : -1;

      at(
        waiterX,
        waiterY - panicHop,
        () => {
          // Tiny scurrying legs
          const step = sin(t * 15) * 4;
          ink([[0, -10], [-2 + step, 0]], 1.6);
          ink([[1, -10], [2 - step, 0]], 1.6);
          // Body + crisp white waiter apron
          shape([[-4, -10], [-3, -22], [4, -22], [5, -10]], 1.3, C.storm, { a: 1, dx: 0, dy: 0, k: 1 });
          shape([[-2, -16], [4, -16], [4, -9], [-2, -9]], 1.0, EYE, { a: 1, dx: 0, dy: 0, k: 1 });
          // Head
          dot(1, -26, 3.6, C.ink);
          dot(2.5, -26.5, 1.0, EYE);
          // Raised arm holding tray
          ink([[3, -19], [9, -24], [12, -28]], 1.4);
          // Teetering tray + towering 4-cup stack!
          at(
            12,
            -28,
            () => {
              ink([[-7, 0], [8, 0]], 1.6);
              // Four stacked cups wobbling wildly
              for (let i = 0; i < 4; i++) {
                const cx = sin(t * 6.5 + i * 0.5) * (i * 1.1);
                const cy = -4 - i * 5.2;
                shape(
                  [[cx - 3, cy], [cx + 3, cy], [cx + 2.2, cy + 4.5], [cx - 2.2, cy + 4.5]],
                  1.0,
                  i % 2 ? C.yel : C.coral,
                  { a: 0.95, dx: 0, dy: 0, k: 1 },
                );
              }
            },
            wobble,
          );
        },
        0,
        face,
        1,
      );

      // Tiny bistro table waiting on the far-left quay
      const tabX = m - 64;
      const tabY = farQuayY - 12;
      ink([[tabX, tabY], [tabX, tabY - 12]], 1.3);
      ink([[tabX - 8, tabY - 12], [tabX + 8, tabY - 12]], 1.5);
      dot(tabX, tabY - 15, 2.0, C.yel);

      // 3) Tiny canal boat with an accordion player + bobbing coral balloon gliding across the far water
      pen.seed = 42300;
      const bLoop = wrap(t + 3.5, 14);
      if (bLoop < 11.5) {
        const bu = bLoop / 11.5;
        const bx = lerp(m - hw - 18, m + hw + 28, bu);
        const by = farWaterY + 9 + sin(t * 3.4) * 1.6;
        const squeeze = sin(t * 9) * 2.5;

        at(bx, by, () => {
          // Tiny hull
          shape(
            [[-20, -4], [20, -5], [14, 3], [-15, 3]],
            1.4,
            C.coral,
            { a: 0.88, dx: 0.4, dy: 0.3, k: 1 },
          );
          // Tiny musician playing an accordion in the middle
          dot(-2, -18, 3.4, C.ink);
          ink([[-2, -14], [-2, -5]], 2.6, { c: C.teal });
          // Squeezing accordion box
          shape(
            [[-6 - squeeze * 0.5, -13], [3 + squeeze * 0.5, -13], [3 + squeeze * 0.5, -7], [-6 - squeeze * 0.5, -7]],
            1.1,
            C.yel,
            { a: 0.95, dx: 0, dy: 0, k: 1 },
          );
          // Tiny floating musical note drifting up from the accordion
          const nu = wrap(t * 0.9, 1);
          pen.alpha = depthAlpha * sin(nu * PI);
          dot(6 + sin(nu * 6) * 3, -20 - nu * 18, 2.0, C.yel);
          ink([[8 + sin(nu * 6) * 3, -20 - nu * 18], [8 + sin(nu * 6) * 3, -27 - nu * 18]], 1.1, { c: C.yel });
          pen.alpha = depthAlpha;

          // Huge cheerful balloon bobbing from the stern
          const balX = -15 + sin(t * 2.4) * 4;
          const balY = -38 + cos(t * 2.8) * 2.5;
          ink([[-14, -4], [balX + 1, -18], [balX, balY + 9]], 1.0, { a: 0.7 });
          shape(oval(balX, balY, 7.5, 9.5, 10), 1.3, C.coral, { a: 0.92, dx: 0.4, dy: 0.3, k: 1 });
          dot(balX - 2.5, balY - 3, 1.5, EYE, 0.7);

          // Tiny passenger bird perched on the bow
          dot(14, -9, 2.4, EYE);
          dot(15.5, -9.5, 0.8, PUPIL);
          ink([[16.5, -9], [19, -8.5]], 1.1, { c: C.yel });
          // Gentle wake ripple behind the tiny boat
          ink([[-24, 3], [-34, 4.5]], 1.0, { c: C.teal, a: 0.65 });
          ink([[-22, 6], [-30, 7]], 0.9, { c: C.teal, a: 0.5 });
        });
      }

      // 4) Tiny paper boat bobbing gently near the moored punt
      pen.seed = 42400;
      const pbX = m - 2 + sin(t * 1.1) * 9;
      const pbY = bot - 5 + sin(t * 4.2) * 1.2;
      at(
        pbX,
        pbY,
        () => {
          shape([[-8, 0], [8, 0], [5, 3], [-5, 3]], 1.0, EYE, { a: 0.9, dx: 0, dy: 0, k: 1 });
          shape([[-4, 0], [0, -7], [4, 0]], 1.0, EYE, { a: 0.9, dx: 0, dy: 0, k: 1 });
        },
        sin(t * 3.1) * 0.14,
      );

      pen.alpha = 1;
      g.restore();
    },
  };
};
