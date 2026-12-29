/**
 * Lively Utrecht wharf terraces right beside the canal: string lights, café tables,
 * candles, and friends clinking glasses, chatting, and laughing on both sides of the wharf.
 */
import { createFigures } from '@/lib/ink/figures';
import { clamp, ease, lerp, wrap } from '@/lib/ink/math';
import { EYE, PUPIL } from '@/lib/ink/palette';
import { oval, type Point } from '@/lib/ink/pen';
import type { Act } from './types';

const { sin, cos, abs, max, PI } = Math;

interface GuestSpec {
  side: -1 | 1;
  skin: number;
  nose: 'spike' | 'bulb' | 'hook' | 'ski';
  shirt: string;
  hair: string;
  hat?: string;
}

export const canalTerrace: Act = (pen, stage) => {
  const { ink, shape, wash, blot, dot, at, palette: C } = pen;
  const { plan: L, anchors, xl, xr } = stage;
  const WY = anchors.wharfY;
  const { hose, head, glyph } = createFigures(pen);

  /** Warm festoon string lights draped along the brick wharf wall. */
  function stringLights(t: number, x0: number, x1: number, seed: number) {
    pen.seed = seed;
    const y0 = WY - 108;
    const sag = 18;
    const mid = (x0 + x1) / 2;
    ink([[x0, y0], [mid, y0 + sag], [x1, y0]], 1.2, { a: 0.65 });
    const count = max(4, Math.round((x1 - x0) / 34));
    for (let i = 1; i < count; i++) {
      const u = i / count;
      const bx = lerp(x0, x1, u);
      const by = y0 + 4 * sag * u * (1 - u);
      const twinkle = 0.72 + 0.28 * sin(t * 2.6 + i * 1.3 + seed);
      wash(oval(bx, by + 4, 8, 8, 8), C.yel, {
        a: (C.light ? 0.22 : 0.2) * twinkle,
        dx: 0,
        dy: 0,
        k: 1,
        r: 0.5,
      });
      dot(bx, by + 3.5, 2.5, C.yel, 0.95);
      ink([[bx, by], [bx, by + 2]], 0.9, { a: 0.7 });
    }
  }

  /** One seated terrace guest, facing inward toward the table (`side = -1` sits left facing right). */
  function seatedGuest(
    t: number,
    tableX: number,
    g: GuestSpec,
    toast: number,
    laugh: number,
    phaseOffset: number,
  ) {
    const face = (g.side === -1 ? 1 : -1) as 1 | -1;
    const sx = tableX + g.side * 34;
    const bob = sin(t * 2.8 + phaseOffset) * 1.1 + laugh * abs(sin(t * 9 + phaseOffset)) * 2.2;

    at(
      sx,
      WY,
      () => {
        // Simple bentwood café chair behind the guest
        ink([[-14, 0], [-11, -30], [-15, -56]], 1.8);
        ink([[6, 0], [8, -28]], 1.7);
        ink([[-12, -29], [10, -29]], 2.1);

        // Seated legs tucked under table
        hose(2, -28, 12, -16, -2, 3.3);
        hose(12, -16, 10, -1, 1, 3.3);
        hose(-2, -27, 6, -15, -2, 3.2);
        hose(6, -15, 4, -1, 1, 3.2);

        // Torso leaning slightly in when clinking glasses or leaning back when laughing
        const lean = toast * 0.16 - laugh * 0.12;
        at(
          0,
          -28 + bob,
          () => {
            shape(
              [[-11, 2], [-10, -26], [-5, -33], [7, -33], [11, -24], [10, 2]],
              1.9,
              g.shirt,
              { dx: -1, dy: 0.8 },
            );

            // Front arm raising a glass to toast, or gesturing while chatting
            const armX = lerp(14, 24, toast) + sin(t * 3.4 + phaseOffset) * (1 - toast) * 3;
            const armY = lerp(-12, -28, toast) - cos(t * 3.4 + phaseOffset) * (1 - toast) * 2;
            hose(5, -24, armX, armY, 5, 3.2);
            dot(armX, armY, 2.6);

            // Wine / beer glass in hand
            at(
              armX + 2,
              armY - 2,
              () => {
                ink([[0, 0], [0, -6]], 1.2);
                shape(
                  [[-3.5, -13], [3.5, -13], [2.5, -6], [-2.5, -6]],
                  1.1,
                  g.side === -1 ? C.yel : C.coral,
                  { a: 0.9, dx: 0, dy: 0, k: 1 },
                );
              },
              toast * 0.25,
            );

            // Head (happy smiling or laughing with shut eyes)
            at(2, -37, () => {
              head(0.84, {
                nose: g.nose,
                skin: g.skin,
                tilt: -0.06 - laugh * 0.16 + toast * 0.06,
                ex: 1.4,
                ey: 0,
                brow: 2 + laugh * 3 + toast * 2,
                shut: laugh > 0.35 || toast > 0.6,
                open: laugh > 0.55,
              });
              // Hair / beret
              if (g.hat) {
                shape(
                  [[-15, -30], [-10, -42], [4, -44], [14, -36], [10, -30]],
                  1.5,
                  g.hat,
                  { a: 1, dx: 0.3, dy: 0.2, k: 1 },
                );
                dot(0, -45, 2.2, g.hat);
              } else {
                shape(
                  [[-15, -20], [-16, -35], [-4, -42], [9, -37], [6, -32], [-7, -30], [-11, -16]],
                  1.5,
                  g.hair,
                  { a: 1, dx: 0.2, dy: 0.2, k: 1 },
                );
              }
            });
          },
          lean,
        );
      },
      0,
      face,
      1,
    );
  }

  /** Cozy café table with two friends toasting, chatting, and laughing. */
  function terraceTable(
    t: number,
    tableX: number,
    leftGuest: GuestSpec,
    rightGuest: GuestSpec,
    loopOffset: number,
    seed: number,
  ) {
    pen.seed = seed;
    const cycle = wrap(t + loopOffset, 8.5);
    // Toast beat: 2.0..3.6s (glasses lift and clink at 2.8s!)
    const toastUp = ease(clamp((cycle - 2.0) / 0.7));
    const toastDown = ease(clamp((cycle - 3.1) / 0.7));
    const toast = clamp(toastUp - toastDown);
    const clink = clamp(1 - abs(cycle - 2.85) / 0.35);
    // Laugh beat: 4.5..6.8s
    const laugh =
      ease(clamp((cycle - 4.5) / 0.45)) * (1 - ease(clamp((cycle - 6.3) / 0.55)));

    // Guests seated left and right
    seatedGuest(t, tableX, leftGuest, toast, laugh, loopOffset);
    seatedGuest(t, tableX, rightGuest, toast, laugh, loopOffset + 1.4);

    // Bistro table in front of knees
    ink([[tableX, WY], [tableX, WY - 36]], 2.2);
    ink([[tableX - 11, WY], [tableX + 11, WY]], 2.2);
    shape(
      [[tableX - 22, WY - 37], [tableX + 22, WY - 37], [tableX + 20, WY - 33], [tableX - 20, WY - 33]],
      1.7,
      C.ochre,
      { a: 0.92, dx: 0.4, dy: 0.3, k: 1 },
    );

    // Flickering table candle + tiny bottle
    const flicker = 0.8 + 0.2 * sin(t * 14 + seed);
    shape([[tableX - 2, WY - 37], [tableX + 2, WY - 37], [tableX + 2, WY - 43], [tableX - 2, WY - 43]], 1.0, EYE, {
      a: 1,
      dx: 0,
      dy: 0,
      k: 1,
    });
    wash(oval(tableX, WY - 46, 7 * flicker, 7 * flicker, 8), C.yel, {
      a: C.light ? 0.26 : 0.24,
      dx: 0,
      dy: 0,
      k: 1,
      r: 0.4,
    });
    dot(tableX, WY - 46, 2.0 * flicker, C.yel);
    // Tiny green/teal bottle
    shape([[tableX + 8, WY - 37], [tableX + 12, WY - 37], [tableX + 11, WY - 48], [tableX + 9, WY - 48]], 1.0, C.teal, {
      a: 0.9,
      dx: 0,
      dy: 0,
      k: 1,
    });

    // Little yellow clink sparkle right where their glasses meet!
    if (clink > 0.1) {
      pen.seed = seed + 50;
      at(tableX, WY - 74 - clink * 4, () => glyph(2, C.yel), 0, 0.55 * clink);
    }
    // Floating musical note / giggle glyph when laughing
    if (laugh > 0.3) {
      const lu = wrap((cycle - 4.5) / 2.0, 1);
      const kl = 0.5 * sin(lu * PI);
      if (kl > 0.08) {
        pen.seed = seed + 70;
        at(tableX + sin(lu * 5) * 6, WY - 86 - lu * 22, () => glyph(0, C.coral), 0, kl);
      }
    }
  }

  /** Potted terrace plant on the brick wharf ledge for extra coziness. */
  function pottedPlant(x: number, seed: number) {
    pen.seed = seed;
    shape([[x - 7, WY - 14], [x + 7, WY - 14], [x + 5, WY], [x - 5, WY]], 1.4, C.coral, {
      a: 0.85,
      dx: 0.3,
      dy: 0.3,
      k: 1,
    });
    ink([[x, WY - 14], [x - 5, WY - 24]], 1.6, { c: C.teal });
    ink([[x, WY - 14], [x + 1, WY - 28]], 1.6, { c: C.teal });
    ink([[x, WY - 14], [x + 6, WY - 23]], 1.6, { c: C.teal });
    dot(x - 5, WY - 25, 2.3, C.teal);
    dot(x + 1, WY - 29, 2.5, C.teal);
    dot(x + 6, WY - 24, 2.3, C.teal);
  }

  return {
    draw(t) {
      if (L.bridge) {
        // Left canal terrace (left of the wharf stairs, x = 20..335)
        const leftStart = max(xl + 16, 18);
        const leftEnd = L.st0 - 20;
        stringLights(t, leftStart, leftEnd, 43100);
        pottedPlant(172, 43120);
        terraceTable(
          t,
          96,
          { side: -1, skin: 3, nose: 'ski', shirt: C.coral, hair: C.ochre },
          { side: 1, skin: 1, nose: 'bulb', shirt: C.teal, hair: PUPIL, hat: C.yel },
          0.6,
          43200,
        );
        terraceTable(
          t,
          252,
          { side: -1, skin: 2, nose: 'hook', shirt: C.yel, hair: '#2e2824' },
          { side: 1, skin: 0, nose: 'spike', shirt: C.storm, hair: C.coral },
          4.4,
          43300,
        );

        // Right canal terrace (right of the bridge, x = b1 + 16 .. xr)
        const rightStart = L.b1 + 14;
        const rightEnd = max(rightStart + 140, xr - 12);
        stringLights(t, rightStart, rightEnd, 43400);
        pottedPlant(L.b1 + 22, 43420);
        terraceTable(
          t,
          L.b1 + 78,
          { side: -1, skin: 0, nose: 'bulb', shirt: C.teal, hair: C.ochre, hat: C.coral },
          { side: 1, skin: 4, nose: 'ski', shirt: C.ochre, hair: '#2e2824' },
          2.2,
          43450,
        );
      } else {
        // Upright mobile layout: cozy left terrace right beside the stairs!
        const leftStart = max(xl + 8, 8);
        const leftEnd = L.st0 - 10;
        stringLights(t, leftStart, leftEnd, 43100);
        terraceTable(
          t,
          82,
          { side: -1, skin: 3, nose: 'ski', shirt: C.coral, hair: C.ochre },
          { side: 1, skin: 1, nose: 'bulb', shirt: C.teal, hair: PUPIL, hat: C.yel },
          0.8,
          43200,
        );
      }
    },
  };
};
