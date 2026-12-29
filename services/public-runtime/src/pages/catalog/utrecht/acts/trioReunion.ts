/**
 * Emma and Ellie stroll in from the left while Nanda walks in from the right.
 * Ellie spots Nanda, bolts ahead and flops down for belly/head pets; Nanda bends
 * to pet her, Emma joins in, and all three walk off together.
 */
import { createFigures } from '@/lib/ink/figures';
import { clamp, ease, lerp, pop, wrap } from '@/lib/ink/math';
import { EYE, FEATHER, PUPIL, SKIN } from '@/lib/ink/palette';
import { oval, type Point } from '@/lib/ink/pen';
import { phase } from '../timeline';
import type { Act } from './types';

const { sin, cos, abs, max, PI } = Math;

/** Seconds per full reunion loop (prime relative to other street loops). */
const LOOP = 29;
/** Shift so OPENING (t = 9) lands squarely in the warm both-petting moment. */
const OFFSET = 2.0;

interface WalkerPose {
  /** Walk phase in radians; null when standing still. */
  walkPhase: number | null;
  /** Forward bend 0..1 (reaching down to pet Ellie). */
  bend: number;
  /** Petting stroke oscillation 0..1. */
  petStroke: number;
  /** Arms open wide in greeting 0..1. */
  welcome: number;
  /** Happy shut eyes. */
  shut?: boolean;
  /** Open smiling mouth. */
  open?: boolean;
  /** Head tilt radians. */
  tilt?: number;
  /** Small happy bounce. */
  hop?: number;
}

interface ElliePose {
  /** Trot/run phase in radians; null when still. */
  runPhase: number | null;
  /** 0 = calm trot, 1 = excited full bound. */
  excited: number;
  /** 0 = standing on all fours, 1 = lying down happily for pets. */
  lie: number;
  /** 0 = neutral, 1 = blissful squinty eyes while being petted. */
  bliss: number;
  /** Tail wag speed multiplier. */
  wag: number;
  /** Vertical hop while bounding. */
  hop: number;
}

export const trioReunion: Act = (pen, stage) => {
  const { ink, shape, blot, dot, at, palette: C } = pen;
  const { road, xl, xr, plan } = stage;
  const { hose, shoe, head, legs, glyph } = createFigures(pen);

  const meetX = plan.bridge ? 548 : 246;
  const enterL = xl - 90;
  const enterR = xr + 90;
  const exitR = xr + 120;

  const slopeAt = (x: number) => (road(x + 12) - road(x - 12)) / 24;

  /**
   * Ellie: Dutch Kooikerhondje — white fluffy coat, chestnut-ochre saddle and mask,
   * black-tipped floppy ears, plumed tail, tan harness. Origin at paws, facing right.
   */
  function drawEllie(t: number, x: number, face: 1 | -1, p: ElliePose) {
    const y = road(x) - p.hop;
    const drop = p.lie * 12;
    const wag = sin(t * (7 + p.wag * 11)) * (4 + p.wag * 7);
    const gallop = p.runPhase !== null ? sin(p.runPhase) : 0;
    const boundTilt = p.runPhase !== null ? -gallop * 0.14 * (0.4 + p.excited * 0.6) : 0;

    pen.seed = 41100;
    at(
      x,
      y,
      () => {
        // Plumed white & ochre tail (wags fast when excited, thumps when lying down)
        const tailBase: Point = [-16, -18 + drop];
        const tailMid: Point = [-25 - p.lie * 3, -24 + drop - wag * 0.4];
        const tailTip: Point = [-32 - p.lie * 5, -31 + drop * 0.8 - wag];
        ink([tailBase, tailMid, tailTip], 5.6, { blunt: true, c: FEATHER, j: 0.45 });
        ink([tailBase, tailMid, tailTip], 1.6, { j: 0.4 });
        dot(tailBase[0] - 3, tailBase[1] - 2, 3.2, C.ochre);

        // Back legs (tucked neatly forward when lying down, bounding when running)
        if (p.lie > 0.55) {
          shape(
            [[-18, -6], [-10, -8], [-5, -1], [-16, 0]],
            1.6,
            FEATHER,
            { a: 1, dx: 0.4, dy: 0.4, k: 1 },
          );
          // Front paws stretched out contentedly in front
          shape(
            [[10, -5], [24, -4], [25, 0], [10, 0]],
            1.6,
            FEATHER,
            { a: 1, dx: 0.4, dy: 0.4, k: 1 },
          );
        } else {
          const stride = p.runPhase !== null ? gallop * (8 + p.excited * 7) : 0;
          const liftB = p.runPhase !== null ? max(0, -gallop) * (5 + p.excited * 5) : 0;
          const liftF = p.runPhase !== null ? max(0, gallop) * (5 + p.excited * 5) : 0;
          // Far legs
          ink([[-10, -14 + drop], [-12 - stride * 0.6, -liftB]], 3.6, { blunt: true, c: FEATHER });
          ink([[-10, -14 + drop], [-12 - stride * 0.6, -liftB]], 1.4);
          ink([[10, -14 + drop], [12 + stride * 0.6, -liftF]], 3.6, { blunt: true, c: FEATHER });
          ink([[10, -14 + drop], [12 + stride * 0.6, -liftF]], 1.4);
          // Near legs
          ink([[-13, -14 + drop], [-15 + stride, -liftF * 0.7]], 4, { blunt: true, c: FEATHER });
          ink([[-13, -14 + drop], [-15 + stride, -liftF * 0.7]], 1.5);
          ink([[13, -14 + drop], [15 - stride, -liftB * 0.7]], 4, { blunt: true, c: FEATHER });
          ink([[13, -14 + drop], [15 - stride, -liftB * 0.7]], 1.5);
        }

        // Fluffy white body
        shape(
          [
            [-18, -14 + drop],
            [-15, -24 + drop],
            [0, -25 + drop],
            [15, -23 + drop],
            [19, -15 + drop],
            [14, -8 + drop * 0.7],
            [-12, -8 + drop * 0.7],
          ],
          1.9,
          FEATHER,
          { a: 1, dx: 0.8, dy: 0.6, k: 1 },
        );

        // Chestnut-ochre saddle patch on back
        blot(
          [[-12, -23 + drop], [2, -24 + drop], [5, -16 + drop], [-8, -15 + drop]],
          C.ochre,
          0.95,
        );

        // Tan harness around chest
        ink([[5, -24 + drop], [9, -15 + drop], [6, -9 + drop * 0.7]], 2.8, { c: C.ochre });
        ink([[10, -21 + drop], [17, -15 + drop]], 2.4, { c: C.ochre });

        // Head (tilts up happily toward Nanda & Emma when lying down)
        const headLift = p.lie * 2;
        const headTilt = p.lie * -0.18 + (p.excited > 0.3 ? -0.1 : 0);
        at(
          18,
          -25 + drop - headLift,
          () => {
            // White muzzle & skull
            shape(
              [[-7, 4], [-9, -6], [-3, -13], [6, -12], [13, -6], [14, -1], [7, 4]],
              1.8,
              FEATHER,
              { a: 1, dx: 0.5, dy: 0.4, k: 1 },
            );
            // Chestnut face mask around eye
            blot([[-5, -11], [5, -11], [7, -4], [-3, -3]], C.ochre, 0.92);
            // Signature floppy Kooiker ear with black feathering tip
            const earBounce = p.runPhase !== null ? abs(gallop) * 5 * (0.4 + p.excited * 0.6) : 0;
            shape(
              [[-3, -9], [-10, -4 - earBounce], [-11, 5 - earBounce], [-4, 6 - earBounce], [-1, -2]],
              1.6,
              C.ochre,
              { a: 1, dx: 0.4, dy: 0.4, k: 1 },
            );
            blot(
              [[-11, 1 - earBounce], [-11, 6 - earBounce], [-4, 7 - earBounce], [-4, 2 - earBounce]],
              PUPIL,
              0.92,
            );
            // Eye: blissful happy squint when petted, alert dot otherwise
            if (p.bliss > 0.35) {
              ink([[1, -6], [4, -8], [7, -6]], 1.6, { c: PUPIL, j: 0.2 });
              dot(3, -3, 2, C.coral, p.bliss * 0.7);
            } else {
              dot(4.5, -6.5, 1.9, PUPIL);
            }
            // Little dark nose + happy pant/smile
            dot(13.2, -4.5, 2.2, PUPIL);
            if (p.excited > 0.4 || p.bliss > 0.4) {
              ink([[8, -1], [11, 1.5], [13, 0]], 1.2, { c: PUPIL });
              blot(oval(10.5, 2.4, 2.1, 2.6, 6), C.coral, 0.9);
            }
          },
          headTilt,
        );
      },
      slopeAt(x) / 2 + boundTilt,
      face * 1.15,
      1.15,
    );
  }

  /**
   * Emma: shoulder-length copper-ochre hair with bangs, round sunglasses perched
   * on top of her head, dark popped-collar coat over white tee with two big ochre buttons.
   */
  function drawEmma(t: number, x: number, face: 1 | -1, p: WalkerPose): Point {
    const y = road(x) - (p.hop ?? 0);
    const lean = p.bend * 0.46;
    const bounce = p.walkPhase !== null ? -abs(sin(p.walkPhase)) * 3 : sin(t * 2.6) * 0.7;
    const sway = p.walkPhase !== null ? sin(p.walkPhase) * 9 : 0;

    // Approximate leash-hand world position so the leash attaches cleanly
    const handLocalX = p.bend > 0.2 ? lerp(18, 34, p.bend) : 18 + sway * 0.6;
    const handLocalY = p.bend > 0.2 ? lerp(-48, -22, p.bend) + sin(p.petStroke * PI) * 4 : -48;
    const leashHand: Point = [x + handLocalX * face, y + handLocalY];

    pen.seed = 41200;
    at(
      x,
      y + bounce,
      () => {
        if (p.walkPhase !== null) {
          legs(-44, p.walkPhase, 15, 10, { w: 3.8, shoe: 1, c: C.ochre });
        } else {
          [-6, 7].forEach((lx, i) => {
            hose(lx * 0.7, -44, lx + p.bend * 3, -2, -2, 3.8);
            shoe(lx + p.bend * 3, 0, 0, 1, i ? C.ochre : null);
          });
        }

        at(
          0,
          -42,
          () => {
            // Back arm
            if (p.bend > 0.15) {
              hose(-5, -31, lerp(-14, 18, p.bend), lerp(-10, 14, p.bend), -6, 3.3);
            } else {
              hose(-5, -31, -16 - sway * 0.7, -8, -5, 3.3);
            }

            // Boxy dark popped-collar coat (`C.storm` so it reads clearly on both themes)
            shape(
              [[-14, 6], [-13, -34], [-9, -43], [9, -42], [13, -32], [15, 6], [0, 8]],
              2,
              C.storm,
              { dx: -1.5, dy: 1 },
            );
            // Crisp white tee peeking down the front
            shape(
              [[-3, -38], [5, -38], [6, 5], [-2, 5]],
              1.4,
              EYE,
              { a: 1, dx: 0, dy: 0, k: 1 },
            );
            // Popped collar wings
            shape([[-11, -38], [-15, -47], [-4, -42]], 1.6, C.storm);
            shape([[8, -38], [13, -46], [4, -41]], 1.6, C.storm);
            // Two signature warm ochre buttons on the coat
            dot(9, -24, 2.7, C.ochre);
            dot(9.5, -11, 2.7, C.ochre);

            // Front arm (holds leash or reaches down to pet Ellie)
            if (p.bend > 0.15) {
              const hx = lerp(16, 38 + sin(p.petStroke * PI) * 5, p.bend);
              const hy = lerp(-8, 25 - cos(p.petStroke * PI) * 4, p.bend);
              hose(6, -30, hx, hy, 7, 3.4);
              dot(hx, hy, 3.1);
            } else {
              hose(6, -30, 18 + sway * 0.6, -6, 5, 3.4);
              dot(18 + sway * 0.6, -6, 3.1);
            }

            // Head + golden-ochre shoulder-length hair + bangs + perched sunglasses
            at(3, -47, () => {
              // Back shoulder-length hair flow
              shape(
                [[-17, -26], [-21, -6], [-16, 10], [-6, 12], [-7, -20]],
                1.8,
                C.ochre,
                { a: 1, dx: 0.6, dy: 0.5, k: 1 },
              );
              head(1.0, {
                nose: 'ski',
                skin: 0,
                tilt: (p.tilt ?? 0) + p.bend * 0.2,
                ex: 1.5,
                ey: p.bend > 0.2 ? 2.2 : 0,
                brow: p.bend > 0.2 ? 4 : 2,
                open: p.open,
                shut: p.shut,
              });
              // Wispy bangs & front golden-ochre hair locks
              shape(
                [[-13, -34], [-2, -43], [11, -39], [14, -30], [5, -31], [-5, -28], [-11, -10], [-16, -12]],
                1.7,
                C.ochre,
                { a: 1, dx: 0.4, dy: 0.3, k: 1 },
              );
              // Round tortoiseshell sunglasses perched on top of her head!
              shape(oval(-2, -44, 5.2, 3.6, 8), 1.4, PUPIL, { a: 1, dx: 0, dy: 0, k: 1, c: C.ochre });
              shape(oval(8, -43, 4.8, 3.4, 8), 1.4, PUPIL, { a: 1, dx: 0, dy: 0, k: 1, c: C.ochre });
              ink([[3, -44], [4.5, -43.5]], 1.4, { c: C.ochre });
            });
          },
          lean,
        );
      },
      slopeAt(x) / 2,
      face,
      1,
    );

    return leashHand;
  }

  /**
   * Nanda: messy dark hair, beard & mustache, warm smile, dark teal-collared jacket.
   */
  function drawNanda(t: number, x: number, face: 1 | -1, p: WalkerPose) {
    const y = road(x) - (p.hop ?? 0);
    const lean = p.bend * 0.48;
    const bounce = p.walkPhase !== null ? -abs(sin(p.walkPhase)) * 3.2 : sin(t * 2.4 + 1) * 0.7;
    const sway = p.walkPhase !== null ? sin(p.walkPhase) * 10 : 0;

    pen.seed = 41300;
    at(
      x,
      y + bounce,
      () => {
        if (p.walkPhase !== null) {
          legs(-47, p.walkPhase, 16, 11, { w: 4.1, shoe: 1.06, c: C.yel });
        } else {
          [-7, 8].forEach((lx, i) => {
            hose(lx * 0.7, -47, lx + p.bend * 4, -2, -2, 4.1);
            shoe(lx + p.bend * 4, 0, 0, 1.06, i ? C.yel : null);
          });
        }

        at(
          0,
          -45,
          () => {
            // Back arm
            if (p.welcome > 0.1) {
              hose(-5, -34, lerp(-14, -26, p.welcome), lerp(-10, -24, p.welcome), -6, 3.6);
            } else if (p.bend > 0.15) {
              hose(-5, -34, lerp(-14, 16, p.bend), lerp(-10, 16, p.bend), -6, 3.6);
            } else {
              hose(-5, -34, -17 - sway * 0.7, -8, -5, 3.6);
            }

            // Collared jacket (`C.teal` so it reads cleanly against both themes)
            shape(
              [[-15, 5], [-14, -36], [-8, -44], [9, -44], [14, -34], [15, 5], [0, 7]],
              2.1,
              C.teal,
              { dx: -1.5, dy: 1 },
            );
            // Collar & front placket
            ink([[4, -41], [5, 5]], 1.4);
            shape([[-10, -40], [-14, -46], [-3, -43]], 1.5, C.teal);
            dot(8, -28, 1.8, C.yel);
            dot(8, -16, 1.8, C.yel);

            // Front arm (opens in welcome, or reaches down to pet Ellie)
            if (p.bend > 0.15) {
              const hx = lerp(18, 40 + sin(p.petStroke * PI) * 6, p.bend);
              const hy = lerp(-8, 27 - cos(p.petStroke * PI) * 4, p.bend);
              hose(6, -33, hx, hy, 8, 3.7);
              dot(hx, hy, 3.3);
            } else if (p.welcome > 0.1) {
              const hx = lerp(16, 29, p.welcome);
              const hy = lerp(-8, -26, p.welcome);
              hose(6, -33, hx, hy, 6, 3.7);
              dot(hx, hy, 3.3);
            } else {
              hose(6, -33, 18 + sway * 0.7, -7, 6, 3.7);
              dot(18 + sway * 0.7, -7, 3.3);
            }

            // Head + messy dark hair + beard & mustache
            at(3, -50, () => {
              head(1.05, {
                nose: 'bulb',
                skin: 2,
                tilt: (p.tilt ?? 0) + p.bend * 0.22,
                ex: 1.5,
                ey: p.bend > 0.2 ? 2.4 : 0,
                brow: p.welcome > 0.2 || p.bend > 0.2 ? 4 : 1,
                open: p.open,
                shut: p.shut,
              });
              // Messy dark hair on top & back
              shape(
                [[-17, -24], [-15, -38], [-5, -45], [5, -44], [12, -37], [6, -34], [-4, -36], [-11, -26]],
                1.7,
                PUPIL,
                { a: 1, dx: 0, dy: 0, k: 1 },
              );
              // Messy hair tufts sticking out
              ink([[-8, -42], [-11, -48]], 2, { c: PUPIL });
              ink([[0, -43], [2, -49]], 2, { c: PUPIL });
              ink([[7, -40], [11, -45]], 1.8, { c: PUPIL });
              // Beard & mustache framing his warm smile
              blot(
                [[-6, -12], [0, -2], [9, 2], [14, -4], [12, -10], [4, -7], [-3, -15]],
                PUPIL,
                0.85,
              );
              ink([[5, -12], [10, -11], [14, -12]], 2.2, { c: PUPIL });
            });
          },
          lean,
        );
      },
      slopeAt(x) / 2,
      face,
      1,
    );
  }

  return {
    draw(t) {
      const s = wrap(t + OFFSET, LOOP);
      if (s > 25.5) return;

      // Timeline windows (seconds inside LOOP):
      // 0.0 - 5.0  approach: Emma & Ellie walk from left; Nanda walks from right
      // 5.0 - 6.8  dash: Ellie gets excited and bolts ahead to Nanda
      // 6.8 - 7.8  flop: Ellie flops down at Nanda's feet; Nanda bends to pet
      // 7.8 - 9.4  nandaPet: Nanda pets Ellie while Emma walks up to join
      // 9.4 - 13.6 bothPet: Both Nanda and Emma pet blissful Ellie together (t=9 OPENING!)
      // 13.6 - 14.8 standUp: Everyone straightens up, Ellie hops to her feet
      // 14.8 - 25.5 walkTogether: All three stroll off happily to the right

      const emmaApproachX = meetX - 126;
      const emmaJoinX = meetX - 58;
      const ellieMeetX = meetX + 5;
      const nandaMeetX = meetX + 68;

      let emmaX: number;
      let emmaFace: 1 | -1 = 1;
      let emmaPose: WalkerPose;

      let nandaX: number;
      let nandaFace: 1 | -1 = -1;
      let nandaPose: WalkerPose;

      let ellieX: number;
      let ellieFace: 1 | -1 = 1;
      let elliePose: ElliePose;

      if (s < 5.0) {
        const u = s / 5.0;
        const spot = phase(s, 0.8, 4.1);
        emmaX = lerp(enterL, emmaApproachX, u);
        ellieX = emmaX + 46 + spot * 10;
        nandaX = lerp(enterR, nandaMeetX, u);

        emmaPose = {
          walkPhase: u * 26,
          bend: 0,
          petStroke: 0,
          welcome: 0,
          open: spot > 0.3,
        };
        nandaPose = {
          walkPhase: u * 26,
          bend: 0,
          petStroke: 0,
          welcome: spot * 0.5,
          open: spot > 0.2,
        };
        elliePose = {
          runPhase: u * 34,
          excited: spot,
          lie: 0,
          bliss: 0,
          wag: spot,
          hop: spot > 0.2 ? abs(sin(s * 14)) * 5 * spot : 0,
        };
      } else if (s < 6.8) {
        // Ellie dashes excitedly ahead to Nanda!
        const u = (s - 5.0) / 1.8;
        emmaX = lerp(emmaApproachX, emmaJoinX - 24, ease(u));
        ellieX = lerp(emmaApproachX + 56, ellieMeetX, ease(u));
        nandaX = nandaMeetX;

        emmaPose = {
          walkPhase: 26 + u * 8,
          bend: 0,
          petStroke: 0,
          welcome: 0,
          open: true,
          tilt: -0.06,
        };
        nandaPose = {
          walkPhase: null,
          bend: ease(phase(u, 0.45, 0.55)) * 0.4,
          petStroke: 0,
          welcome: 1 - phase(u, 0.4, 0.6),
          open: true,
        };
        elliePose = {
          runPhase: 34 + u * 20,
          excited: 1,
          lie: 0,
          bliss: 0,
          wag: 1,
          hop: abs(sin(u * PI * 3)) * 10,
        };
      } else if (s < 7.8) {
        // Ellie flops down happily at Nanda's feet; Nanda bends down to pet her
        const u = (s - 6.8) / 1.0;
        emmaX = lerp(emmaJoinX - 24, emmaJoinX - 16, ease(u));
        ellieX = ellieMeetX;
        nandaX = nandaMeetX;

        emmaPose = {
          walkPhase: 34 + u * 2,
          bend: 0,
          petStroke: 0,
          welcome: 0,
          open: true,
        };
        nandaPose = {
          walkPhase: null,
          bend: lerp(0.4, 1, ease(u)),
          petStroke: ease(phase(u, 0.5, 0.5)),
          welcome: 0,
          open: true,
        };
        elliePose = {
          runPhase: null,
          excited: 1 - ease(u),
          lie: ease(u),
          bliss: ease(phase(u, 0.6, 0.4)),
          wag: 0.9,
          hop: sin(phase(u, 0.35) * PI) * 5,
        };
      } else if (s < 9.4) {
        // Nanda pets Ellie while Emma walks over and bends down to join
        const u = (s - 7.8) / 1.6;
        const walkU = ease(phase(u, 0.65));
        const bendU = ease(phase(u, 0.45, 0.55));
        emmaX = lerp(emmaJoinX - 16, emmaJoinX, walkU);
        ellieX = ellieMeetX;
        nandaX = nandaMeetX;

        emmaPose = {
          walkPhase: u < 0.65 ? 36 + walkU * 4 : null,
          bend: bendU,
          petStroke: bendU * 0.5,
          welcome: 0,
          open: true,
        };
        nandaPose = {
          walkPhase: null,
          bend: 1,
          petStroke: (s - 7.8) * 1.6,
          welcome: 0,
          shut: true,
        };
        elliePose = {
          runPhase: null,
          excited: 0,
          lie: 1,
          bliss: 1,
          wag: 0.85,
          hop: 0,
        };
      } else if (s < 13.6) {
        // Both Nanda and Emma pet blissful Ellie together!
        const petT = s - 9.4;
        emmaX = emmaJoinX;
        ellieX = ellieMeetX;
        nandaX = nandaMeetX;

        emmaPose = {
          walkPhase: null,
          bend: 1,
          petStroke: petT * 1.5,
          welcome: 0,
          shut: petT > 0.4 && petT < 3.8,
        };
        nandaPose = {
          walkPhase: null,
          bend: 1,
          petStroke: petT * 1.5 + 0.7,
          welcome: 0,
          shut: petT > 0.2 && petT < 3.9,
        };
        elliePose = {
          runPhase: null,
          excited: 0,
          lie: 1,
          bliss: 1,
          wag: 0.95,
          hop: 0,
        };
      } else if (s < 14.8) {
        // Everyone stands up together, Ellie hops onto her paws ready to stroll
        const u = (s - 13.6) / 1.2;
        const up = ease(u);
        emmaX = emmaJoinX;
        ellieX = lerp(ellieMeetX, ellieMeetX + 12, up);
        nandaX = nandaMeetX;
        nandaFace = u < 0.6 ? -1 : 1;

        emmaPose = {
          walkPhase: null,
          bend: 1 - up,
          petStroke: 0,
          welcome: 0,
          open: true,
        };
        nandaPose = {
          walkPhase: null,
          bend: 1 - up,
          petStroke: 0,
          welcome: 0,
          open: true,
        };
        elliePose = {
          runPhase: null,
          excited: 0.4,
          lie: 1 - up,
          bliss: 1 - up,
          wag: 0.8,
          hop: sin(phase(u, 0.5, 0.3) * PI) * 8,
        };
      } else {
        // Walk off together to the right: Ellie trotting happily ahead, Emma & Nanda side by side
        const u = (s - 14.8) / 10.7;
        const baseX = lerp(meetX, exitR, u);
        emmaX = baseX - 28;
        nandaX = baseX + 12;
        ellieX = baseX + 66;
        emmaFace = 1;
        nandaFace = 1;
        ellieFace = 1;

        emmaPose = {
          walkPhase: u * 48,
          bend: 0,
          petStroke: 0,
          welcome: 0,
          tilt: -0.04,
        };
        nandaPose = {
          walkPhase: u * 48 + 0.5,
          bend: 0,
          petStroke: 0,
          welcome: 0,
          tilt: -0.04,
        };
        elliePose = {
          runPhase: u * 64,
          excited: 0.35,
          lie: 0,
          bliss: 0,
          wag: 0.65,
          hop: abs(sin(u * 48)) * 2.5,
        };
      }

      // Draw back-to-front: Nanda, Emma, leash, Ellie, and floating hearts/sparkles!
      drawNanda(t, nandaX, nandaFace, nandaPose);
      const leashHand = drawEmma(t, emmaX, emmaFace, emmaPose);

      // Curved leash from Emma's hand to Ellie's harness
      pen.seed = 41400;
      const harnessX = ellieX + 8 * ellieFace;
      const harnessY = road(ellieX) - elliePose.hop - 18 + elliePose.lie * 10;
      const slack = s >= 5.0 && s < 6.8 ? 4 : 18;
      const midX = (leashHand[0] + harnessX) / 2;
      const midY = max(leashHand[1], harnessY) + slack;
      ink([leashHand, [midX, midY], [harnessX, harnessY]], 1.4, { a: 0.72, j: 0.4 });

      drawEllie(t, ellieX, ellieFace, elliePose);

      // Excited sparkle when Ellie spots Nanda and dashes
      if (s >= 4.2 && s < 6.5) {
        const u = clamp((s - 4.2) / 0.5);
        const fade = 1 - phase(s, 0.5, 6.0);
        const k = 0.75 * u * fade;
        if (k > 0.05) {
          pen.seed = 41420;
          at(ellieX + 8, road(ellieX) - 54 - pop(u) * 8, () => glyph(2, C.yel), 0, k);
        }
      }

      // Floating coral hearts while Nanda (and then both Nanda & Emma!) pet Ellie
      if (s >= 8.0 && s < 13.8) {
        pen.seed = 41450;
        const h1 = wrap((s - 8.0) / 1.8, 1);
        const k1 = (0.7 + h1 * 0.25) * sin(h1 * PI);
        if (k1 > 0.05) {
          at(
            ellieX + 4 + sin(h1 * 5) * 6,
            road(ellieX) - 46 - h1 * 48,
            () => glyph(4, C.coral),
            0,
            k1,
          );
        }
        if (s >= 9.6) {
          const h2 = wrap((s - 9.6) / 1.9, 1);
          const k2 = (0.75 + h2 * 0.25) * sin(h2 * PI);
          if (k2 > 0.05) {
            at(
              ellieX - 10 + cos(h2 * 5) * 6,
              road(ellieX) - 50 - h2 * 52,
              () => glyph(4, C.coral),
              0,
              k2,
            );
          }
        }
      }
    },
  };
};
