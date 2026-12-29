/**
 * One partner emerges from the glowing canal-side party cellar and climbs the wharf stairs
 * up to the street, while a red-haired walker and a Kooikerhondje arrive from the left.
 * The dog spots him coming up, lets out two happy barks with a wagging tail, zooms over super
 * fast and flops down for pets right at the top of the stairs, where he has stopped. Both pet
 * her, then all three walk off together to the right, holding hands.
 */
import { createFigures } from '@/lib/ink/figures';
import { ease, lerp, pop, wrap } from '@/lib/ink/math';
import { EYE, FEATHER, PUPIL } from '@/lib/ink/palette';
import { oval, type Point } from '@/lib/ink/pen';
import { OPENING, phase } from '../timeline';
import { throughDoor } from './cellarDoor';
import type { Act } from './types';

const { sin, cos, abs, max, PI } = Math;

/**
 * Seconds per full loop, and the second of it that OPENING (t = 9) shows. The bass player and the poster passerby
 * use the same stairs and door every 21 s: with these numbers, the first reunion after the opening frame starts
 * when both are safely inside, and the petting is over before the bass comes by again.
 */
const WIDE = { loop: 36, opening: 8 }; // both petting the dog
// On the upright page the passerby reads the pillar right where the petting happens, so there they are just setting off
const TALL = { loop: 38, opening: 11.75 };
/** The second inside the loop at which each part starts. */
const CUE = {
  climb: 2.0,
  /** The dog sees his head come up over the edge of the street. */
  spot: 2.5,
  /** First bark while he takes the last steps, the second one as he arrives. */
  bark: 3.3,
  top: 3.9,
  zoom: 4.6,
  flop: 5.4,
  /** The partner has caught up and bends down too. */
  join: 6.7,
  bothPet: 7.4,
  standUp: 10.2,
  stroll: 11.7,
  gone: 22.4,
};

interface WalkerPose {
  /** Walk phase in radians; null when standing still. */
  walkPhase: number | null;
  /** Forward bend 0..1 (reaching down to pet the dog). */
  bend: number;
  /** Petting stroke oscillation 0..1. */
  petStroke: number;
  /** Arms open wide in greeting 0..1. */
  welcome: number;
  /** Holding hands while strolling together. */
  holdHands?: boolean;
  /** Happy shut eyes. */
  shut?: boolean;
  /** Open smiling mouth. */
  open?: boolean;
  /** Head tilt radians. */
  tilt?: number;
  /** Small happy bounce. */
  hop?: number;
}

interface DogPose {
  /** Trot/run phase in radians; null when still. */
  runPhase: number | null;
  /** 0 = calm trot, 1 = excited full zoomie bound. */
  excited: number;
  /** 0..1 happy bark pulse (tilts snout up, opens mouth, emits sound rays). */
  bark: number;
  /** 0..1 zoomie speed-lines behind paws. */
  zoom: number;
  /** 0 = standing on all fours, 1 = lying down happily for pets. */
  lie: number;
  /** 0 = neutral, 1 = blissful squinty eyes while being petted. */
  bliss: number;
  /** Tail wag speed multiplier. */
  wag: number;
  /** Vertical hop while barking or bounding. */
  hop: number;
}

export const trioReunion: Act = (pen, stage) => {
  const { ink, shape, blot, dot, at, palette: C } = pen;
  const { road, xl, xr, plan, anchors } = stage;
  const { hose, shoe, head, legs, glyph } = createFigures(pen);

  const [doorX, wharfY] = anchors.cellarDoor;
  const [footX] = anchors.stepsFoot;
  const [topX, streetY] = anchors.stepsTop;
  // He stops one step from where the stairs end; everybody else comes to him.
  const friendMeetX = topX - 8;
  const dogMeetX = friendMeetX - 63;
  const partnerMeetX = friendMeetX - 126;
  /** How far back the dog is when she starts barking. */
  const dash = plan.bridge ? 96 : 54;
  const { loop, opening } = plan.bridge ? WIDE : TALL;
  const enterL = xl - 90;
  const exitR = xr + 120;

  /** Walk phase after covering `distance`, so feet do not slide. */
  const paces = (distance: number) => (abs(distance) * PI) / 34;
  const slopeAt = (x: number) => (road(x + 12) - road(x - 12)) / 24;

  /**
   * White-and-ochre Kooikerhondje with black-tipped floppy ears, plumed tail, and tan harness.
   * Origin at paws, facing right.
   */
  function drawDog(t: number, x: number, face: 1 | -1, p: DogPose) {
    const y = road(x) - p.hop;
    const drop = p.lie * 12;
    const wag = sin(t * (8 + p.wag * 15)) * (5 + p.wag * 9);
    const gallop = p.runPhase !== null ? sin(p.runPhase) : 0;
    const boundTilt = p.runPhase !== null ? -gallop * 0.16 * (0.4 + p.excited * 0.6) : 0;

    pen.seed = 41100;
    at(
      x,
      y,
      () => {
        // Cartoon speed lines trailing behind during the super-fast dash
        if (p.zoom > 0.1) {
          ink([[-26, -18], [-44 - p.zoom * 14, -18]], 1.5, { c: C.yel, a: p.zoom * 0.75 });
          ink([[-22, -10], [-38 - p.zoom * 18, -10]], 1.4, { a: p.zoom * 0.65 });
          ink([[-24, -4], [-36 - p.zoom * 10, -4]], 1.2, { a: p.zoom * 0.5 });
        }

        // Plumed white & ochre tail (wags like a blur when barking/excited, thumps when lying down)
        const tailBase: Point = [-16, -18 + drop];
        const tailMid: Point = [-25 - p.lie * 3, -24 + drop - wag * 0.45];
        const tailTip: Point = [-32 - p.lie * 5, -31 + drop * 0.8 - wag];
        if (p.wag > 0.85) {
          ink([[-28, -28 + drop], [-35, -36 + drop]], 1.1, { a: 0.45 });
          ink([[-28, -20 + drop], [-36, -22 + drop]], 1.1, { a: 0.45 });
        }
        ink([tailBase, tailMid, tailTip], 5.6, { blunt: true, c: FEATHER, j: 0.45 });
        ink([tailBase, tailMid, tailTip], 1.6, { j: 0.4 });
        dot(tailBase[0] - 3, tailBase[1] - 2, 3.2, C.ochre);

        // Back & front legs (tucked/stretched when lying down, full gallop when zooming)
        if (p.lie > 0.55) {
          shape(
            [[-18, -6], [-10, -8], [-5, -1], [-16, 0]],
            1.6,
            FEATHER,
            { dx: 0.6, dy: -0.5 },
          );
          shape(
            [[10, -5], [24, -4], [25, 0], [10, 0]],
            1.6,
            FEATHER,
            { dx: -0.5, dy: 0.4 },
          );
        } else {
          const stride = p.runPhase !== null ? gallop * (8 + p.excited * 9) : 0;
          const liftB = p.runPhase !== null ? max(0, -gallop) * (5 + p.excited * 6) : 0;
          const liftF = p.runPhase !== null ? max(0, gallop) * (5 + p.excited * 6) : 0;
          ink([[-10, -14 + drop], [-12 - stride * 0.6, -liftB]], 4, { blunt: true, c: FEATHER, j: 0.3 });
          ink([[-10, -14 + drop], [-12 - stride * 0.6, -liftB]], 1.1, { j: 0.4 });
          ink([[10, -14 + drop], [12 + stride * 0.6, -liftF]], 4, { blunt: true, c: FEATHER, j: 0.3 });
          ink([[10, -14 + drop], [12 + stride * 0.6, -liftF]], 1.1, { j: 0.4 });
          ink([[-13, -14 + drop], [-15 + stride, -liftF * 0.7]], 4.4, { blunt: true, c: FEATHER, j: 0.3 });
          ink([[-13, -14 + drop], [-15 + stride, -liftF * 0.7]], 1.2, { j: 0.4 });
          ink([[13, -14 + drop], [15 - stride, -liftB * 0.7]], 4.4, { blunt: true, c: FEATHER, j: 0.3 });
          ink([[13, -14 + drop], [15 - stride, -liftB * 0.7]], 1.2, { j: 0.4 });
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
          { k: 0.7, dx: -1.5, dy: 1 },
        );

        // Chestnut-ochre saddle patch
        blot(
          [[-12, -23 + drop], [2, -24 + drop], [5, -16 + drop], [-8, -15 + drop]],
          C.ochre,
          0.95,
        );

        // Tan harness around chest
        ink([[5, -24 + drop], [10, -17 + drop], [17, -15 + drop], [8, -9 + drop * 0.7]], 2.6, { c: C.ochre, j: 0.4 });

        // Head (tilts up happily when barking or lying down for pets)
        const headLift = p.lie * 2 + p.bark * 3;
        const headTilt = p.lie * -0.18 - p.bark * 0.34 + (p.excited > 0.3 ? -0.1 : 0);
        at(
          18,
          -25 + drop - headLift,
          () => {
            shape(
              [[-7, 4], [-9, -6], [-3, -13], [6, -12], [13, -6], [14, -1], [7, 4]],
              1.8,
              FEATHER,
              { dx: 0.8, dy: -0.5 },
            );
            blot([[-5, -11], [5, -11], [7, -4], [-3, -3]], C.ochre, 0.92);
            const earBounce =
              (p.runPhase !== null ? abs(gallop) * 6 * (0.4 + p.excited * 0.6) : 0) +
              p.bark * 4;
            shape(
              [[-3, -9], [-10, -4 - earBounce], [-11, 5 - earBounce], [-4, 6 - earBounce], [-1, -2]],
              1.6,
              C.ochre,
              { dx: 0.6, dy: -0.4 },
            );
            blot(
              [[-11, 1 - earBounce], [-11, 6 - earBounce], [-4, 7 - earBounce], [-4, 2 - earBounce]],
              PUPIL,
              0.9,
            );
            if (p.bliss > 0.35 || p.bark > 0.4) {
              ink([[1, -6], [4, -8], [7, -6]], 1.6, { c: PUPIL, j: 0.2 });
              dot(3, -3, 2, C.coral, max(p.bliss, p.bark) * 0.7);
            } else {
              dot(4.5, -6.5, 1.9, PUPIL);
            }
            dot(13.2, -4.5, 2.2, PUPIL);
            if (p.bark > 0.25) {
              // Happy open barking muzzle + wordless sound-burst rays
              shape([[7, -1], [14, -1], [13, 4], [8, 3]], 1.2, C.coral, {
                dx: 0.3,
                dy: 0.2,
                fill: PUPIL,
                c: PUPIL,
              });
              const r0 = 17;
              const r1 = 23 + p.bark * 6;
              ink([[r0, -7], [r1, -12]], 1.8, { c: C.yel, a: p.bark });
              ink([[r0 + 1, -2], [r1 + 2, -3]], 1.8, { c: C.yel, a: p.bark });
              ink([[r0, 3], [r1, 7]], 1.8, { c: C.yel, a: p.bark });
            } else if (p.excited > 0.4 || p.bliss > 0.4) {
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
   * Red-haired walker with bangs, dark popped-collar coat over a white tee
   * with two ochre buttons.
   */
  function drawPartner(t: number, x: number, face: 1 | -1, p: WalkerPose): Point {
    const y = road(x) - (p.hop ?? 0);
    const lean = p.bend * 0.46;
    const bounce = p.walkPhase !== null ? -abs(sin(p.walkPhase)) * 3 : sin(t * 2.6) * 0.7;
    const sway = p.walkPhase !== null ? sin(p.walkPhase) * 9 : 0;

    const handLocalX = p.bend > 0.2 ? lerp(18, 38, p.bend) : 18 + sway * 0.6;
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
            if (p.bend > 0.15) {
              hose(-5, -31, lerp(-14, 18, p.bend), lerp(-10, 14, p.bend), -6, 3.3);
            } else {
              hose(-5, -31, -16 - sway * 0.7, -8, -5, 3.3);
            }

            // Boxy dark popped-collar coat
            shape(
              [[-14, 6], [-13, -34], [-9, -43], [9, -42], [13, -32], [15, 6], [0, 8]],
              2.1,
              C.storm,
              { dx: -2.2, dy: 1.4 },
            );
            // White tee peeking down the front
            shape(
              [[-3, -38], [5, -38], [6, 5], [-2, 5]],
              1.4,
              EYE,
              { dx: 0.5, dy: -0.4 },
            );
            shape([[-11, -38], [-15, -47], [-4, -42]], 1.6, C.storm, { dx: -0.4, dy: 0.3 });
            shape([[8, -38], [13, -46], [4, -41]], 1.6, C.storm, { dx: 0.4, dy: -0.3 });
            dot(9, -24, 2.7, C.ochre);
            dot(9.5, -11, 2.7, C.ochre);

            // Front arm (holds leash, holds partner's hand, or reaches down to pet the dog)
            if (p.bend > 0.15) {
              const hx = lerp(16, 38 + sin(p.petStroke * PI) * 5, p.bend);
              const hy = lerp(-8, 25 - cos(p.petStroke * PI) * 4, p.bend);
              hose(6, -30, hx, hy, 7, 3.4);
              dot(hx, hy, 3.1);
            } else if (p.holdHands) {
              const swing = sin(p.walkPhase ?? 0) * 5;
              hose(6, -30, 18 + swing * 0.4, -7 - abs(swing) * 0.4, 4, 3.4);
              dot(18 + swing * 0.4, -7 - abs(swing) * 0.4, 3.2);
            } else {
              hose(6, -30, 18 + sway * 0.6, -6, 5, 3.4);
              dot(18 + sway * 0.6, -6, 3.1);
            }

            // Head + rich coppery-red shoulder-length hair with bangs
            at(3, -47, () => {
              shape(
                [[-17, -26], [-21, -6], [-16, 10], [-6, 12], [-7, -20]],
                1.8,
                C.coral,
                { dx: 1.2, dy: -0.6 },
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
              shape(
                [[-13, -34], [-2, -43], [11, -39], [14, -30], [5, -31], [-5, -28], [-11, -10], [-16, -12]],
                1.7,
                C.coral,
                { dx: 0.7, dy: -0.4 },
              );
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
   * Cheerful clean-shaven walker with messy dark hair, warm smile, and collared teal jacket.
   */
  function drawFriend(t: number, x: number, face: 1 | -1, p: WalkerPose, yOverride?: number) {
    const y = (yOverride ?? road(x)) - (p.hop ?? 0);
    const tiltSlope = yOverride !== undefined ? 0 : slopeAt(x) / 2;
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
            if (p.welcome > 0.1) {
              hose(-5, -34, lerp(-14, -26, p.welcome), lerp(-10, -24, p.welcome), -6, 3.6);
            } else if (p.bend > 0.15) {
              hose(-5, -34, lerp(-14, 16, p.bend), lerp(-10, 16, p.bend), -6, 3.6);
            } else if (p.holdHands) {
              const swing = sin(p.walkPhase ?? 0) * 5;
              hose(-5, -34, -18 + swing * 0.4, -10 - abs(swing) * 0.4, -4, 3.6);
              dot(-18 + swing * 0.4, -10 - abs(swing) * 0.4, 3.2);
            } else {
              hose(-5, -34, -17 - sway * 0.7, -8, -5, 3.6);
            }

            shape(
              [[-15, 5], [-14, -36], [-8, -44], [9, -44], [14, -34], [15, 5], [0, 7]],
              2.1,
              C.teal,
              { dx: -2.2, dy: 1.4 },
            );
            ink([[4, -41], [5, 5]], 1.4);
            shape([[-10, -40], [-14, -46], [-3, -43]], 1.5, C.teal);
            dot(8, -28, 1.8, C.yel);
            dot(8, -16, 1.8, C.yel);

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

            // Clean-shaven happy head + thick, wavy full head of dark hair
            at(3, -50, () => {
              // Back volume of hair behind the head
              shape(
                [[-20, -14], [-22, -32], [-14, -46], [2, -49], [14, -43], [16, -32], [-6, -24], [-14, -10]],
                1.9,
                '#2e2824',
                { dx: 0.8, dy: 0.6 },
              );
              head(1.05, {
                nose: 'bulb',
                skin: 2,
                tilt: (p.tilt ?? 0) + p.bend * 0.22,
                ex: 1.5,
                ey: p.bend > 0.2 ? 2.4 : 0,
                brow: p.welcome > 0.2 || p.bend > 0.2 ? 5 : 3,
                open: p.open ?? false,
                shut: p.shut,
              });
              // Thick messy crown + forehead bangs (distinct from dark sky in both themes)
              shape(
                [
                  [-19, -20],
                  [-20, -37],
                  [-11, -49],
                  [1, -51],
                  [12, -46],
                  [18, -36],
                  [15, -28],
                  [9, -32],
                  [4, -27],
                  [-3, -32],
                  [-9, -25],
                  [-13, -15],
                ],
                1.9,
                '#2e2824',
                { dx: 0.6, dy: 0.5 },
              );
              // Messy wavy tufts & texture on top
              ink([[-12, -46], [-16, -54]], 2.2);
              ink([[-2, -49], [1, -57]], 2.1);
              ink([[7, -46], [12, -53]], 2.0);
              ink([[-16, -38], [-7, -42], [4, -39]], 1.3, { a: 0.5 });
              ink([[2, -44], [9, -40]], 1.1, { a: 0.4 });
            });
          },
          lean,
        );
      },
      tiltSlope,
      face,
      1,
    );
  }

  const STILL: WalkerPose = { walkPhase: null, bend: 0, petStroke: 0, welcome: 0 };

  /** Off to the right together: how far along, and whether they are laughing at something. */
  function strolling(s: number) {
    const u = phase(s, CUE.gone - CUE.stroll, CUE.stroll);
    return {
      walkPhase: u * 48,
      ahead: lerp(0, exitR - friendMeetX, u),
      laughing: sin((s - CUE.stroll) * 2.2) > 0.35,
    };
  }

  /** Out of the cellar, up the stairs, and there he stays, facing left, until they all leave. */
  function friendAt(s: number, barkWave: number, up: number) {
    const face: 1 | -1 = up < 0.8 ? -1 : 1;

    if (s < CUE.climb) {
      // In from behind the door jamb, then along the wharf to the foot of the stairs
      const from = doorX + 76;
      const x = lerp(from, footX, s / CUE.climb);
      return { x, y: wharfY, face, inDoor: x > doorX - 6, pose: { ...STILL, walkPhase: paces(x - from) } };
    }
    if (s < CUE.top) {
      const u = phase(s, CUE.top - CUE.climb, CUE.climb);
      return {
        x: lerp(footX, topX, u),
        y: lerp(wharfY, streetY, u),
        face,
        inDoor: false,
        pose: { ...STILL, walkPhase: u * 16, hop: abs(sin(u * PI * 7)) * 3.5 },
      };
    }
    if (s < CUE.stroll) {
      // One step onto the flat, arms wide, down to the dog, and up again: he never leaves the top of the stairs
      const step = phase(s, 0.3, CUE.top);
      const down = ease(phase(s, 1.1, CUE.flop - 0.35)) * (1 - ease(up / 0.5));
      const stroke = max(0, s - CUE.flop - 0.5);
      return {
        x: lerp(topX, friendMeetX, step),
        y: undefined,
        face,
        inDoor: false,
        pose: {
          ...STILL,
          walkPhase: step < 1 ? 16 + step * PI : null,
          bend: down,
          petStroke: stroke * 1.5,
          welcome: ease(phase(s, 0.35, CUE.top)) * (1 - ease(phase(s, 0.45, CUE.flop - 0.5))),
          shut: barkWave > 0.3 || s > CUE.zoom,
          hop: barkWave * 4,
        },
      };
    }
    const { walkPhase, ahead, laughing } = strolling(s);
    return {
      x: friendMeetX + ahead,
      y: undefined,
      face,
      inDoor: false,
      pose: {
        ...STILL,
        walkPhase,
        holdHands: true,
        shut: laughing,
        tilt: laughing ? -0.1 : -0.03,
        hop: laughing ? abs(sin(s * 7 + 0.6)) * 2.2 : 0,
      },
    };
  }

  /** In from the left on the other end of the leash, over to the pair of them, and then to his side. */
  function partnerAt(s: number, barkWave: number, up: number): { x: number; pose: WalkerPose } {
    const pauseX = partnerMeetX - dash + 28;
    const besideX = friendMeetX - 36;

    if (s < CUE.zoom) {
      const x = lerp(enterL, pauseX, phase(s, CUE.bark));
      return {
        x,
        pose: {
          ...STILL,
          walkPhase: s < CUE.bark ? paces(x - enterL) : null,
          shut: barkWave > 0.4,
          tilt: s < CUE.bark ? 0 : -0.06,
        },
      };
    }
    if (s < CUE.standUp) {
      const x = lerp(pauseX, partnerMeetX, phase(s, CUE.join - CUE.zoom, CUE.zoom));
      const bend = ease(phase(s, CUE.bothPet - CUE.join, CUE.join));
      return {
        x,
        pose: {
          ...STILL,
          walkPhase: s < CUE.join ? paces(x - pauseX) : null,
          bend,
          petStroke: max(0, s - CUE.bothPet) * 1.5 + 0.5 * bend,
          shut: true,
        },
      };
    }
    if (s < CUE.stroll) {
      // Straightens up and steps in close enough to take his hand
      const x = lerp(partnerMeetX, besideX, phase(up, 0.65, 0.35));
      return {
        x,
        pose: { ...STILL, walkPhase: up > 0.35 ? paces(x - partnerMeetX) : null, bend: 1 - ease(up / 0.4), shut: true },
      };
    }
    const { walkPhase, ahead, laughing } = strolling(s);
    return {
      x: besideX + ahead,
      pose: {
        ...STILL,
        walkPhase,
        holdHands: true,
        shut: laughing,
        tilt: laughing ? 0.08 : -0.04,
        hop: laughing ? abs(sin(s * 7)) * 2.2 : 0,
      },
    };
  }

  /** Trot, spot him, bark twice, zoom, flop, get petted, and lead the way home. */
  function dogAt(s: number, spotted: number, barkWave: number, up: number): { x: number; pose: DogPose } {
    const still: DogPose = { runPhase: null, excited: 0, bark: 0, zoom: 0, lie: 0, bliss: 0, wag: 1, hop: 0 };
    const barkX = dogMeetX - dash;
    /** At their feet, between the two of them. */
    const heelX = friendMeetX - 24;

    if (s < CUE.bark) {
      const u = s / CUE.bark;
      return {
        x: lerp(enterL + 46, barkX, u),
        pose: {
          ...still,
          runPhase: u * 24,
          excited: spotted,
          wag: spotted,
          hop: abs(sin(s * 14)) * 4 * spotted,
        },
      };
    }
    if (s < CUE.zoom) {
      return { x: barkX, pose: { ...still, excited: 1, bark: barkWave, wag: 1.5, hop: barkWave * 9 } };
    }
    if (s < CUE.flop) {
      const u = phase(s, CUE.flop - CUE.zoom, CUE.zoom);
      return {
        x: lerp(barkX, dogMeetX, ease(u)),
        pose: {
          ...still,
          runPhase: u * 26,
          excited: 1,
          zoom: sin(u * PI),
          wag: 1.4,
          hop: abs(sin(u * PI * 3)) * 12,
        },
      };
    }
    if (s < CUE.standUp) {
      const u = phase(s, 0.9, CUE.flop);
      return {
        x: dogMeetX,
        pose: {
          ...still,
          excited: 1 - ease(u),
          lie: ease(u),
          bliss: ease(phase(u, 0.4, 0.6)),
          wag: 1.1,
          hop: sin(phase(u, 0.35) * PI) * 5,
        },
      };
    }
    if (s < CUE.stroll) {
      // Back on her paws and up to heel
      const run = phase(up, 0.5, 0.4);
      return {
        x: lerp(dogMeetX, heelX, ease(run)),
        pose: {
          ...still,
          runPhase: run > 0 && run < 1 ? run * 8 : null,
          excited: 0.4,
          lie: 1 - ease(up / 0.3),
          bliss: 1 - ease(up / 0.3),
          wag: 0.9,
        },
      };
    }
    // Out in front as soon as they set off
    const { walkPhase, ahead } = strolling(s);
    return {
      x: heelX + ahead + ease(phase(s, 1.6, CUE.stroll + 0.2)) * 76,
      pose: { ...still, runPhase: walkPhase * 1.33, excited: 0.35, wag: 0.75, hop: abs(sin(walkPhase)) * 2.5 },
    };
  }

  return {
    draw(t) {
      const s = wrap(t - OPENING + opening, loop);
      if (s > CUE.gone) return;

      const barking = phase(s, CUE.zoom - CUE.bark, CUE.bark);
      const barkWave = max(0, sin(barking * PI * 4));
      const spotted = phase(s, 0.6, CUE.spot);
      const up = phase(s, CUE.stroll - CUE.standUp, CUE.standUp);

      const friend = friendAt(s, barkWave, up);
      const partner = partnerAt(s, barkWave, up);
      const { x: dogX, pose: dogPose } = dogAt(s, spotted, barkWave, up);

      // Draw back-to-front: partner on right (clipped to doorway while emerging), red-haired walker, leash, dog, sparkles & hearts
      const drawHim = () => drawFriend(t, friend.x, friend.face, friend.pose, friend.y);
      if (friend.inDoor) throughDoor(pen, stage, drawHim);
      else drawHim();
      const leashHand = drawPartner(t, partner.x, 1, partner.pose);

      // Curved leash from walker's hand to dog's harness
      pen.seed = 41400;
      const harnessX = dogX + 8;
      const harnessY = road(dogX) - dogPose.hop - 18 + dogPose.lie * 10;
      const slack = lerp(18, 3, dogPose.zoom);
      const midX = (leashHand[0] + harnessX) / 2;
      const midY = max(leashHand[1], harnessY) + slack;
      ink([leashHand, [midX, midY], [harnessX, harnessY]], 1.4, { a: 0.72, j: 0.4 });

      drawDog(t, dogX, 1, dogPose);

      // Excited sparkle when dog spots him and barks
      if (s >= CUE.spot && s < CUE.zoom + 0.4) {
        const u = phase(s, 0.5, CUE.spot);
        const fade = 1 - phase(s, 0.4, CUE.zoom);
        const k = 0.75 * u * fade;
        if (k > 0.05) {
          pen.seed = 41420;
          at(dogX + 8, road(dogX) - 56 - pop(u) * 8, () => glyph(2, C.yel), 0, k);
        }
      }

      // Floating coral hearts while petting — and a gentle little heart as they stroll off holding hands
      if (s >= CUE.flop + 0.8 && s < CUE.standUp + 0.2) {
        pen.seed = 41450;
        const h1 = wrap((s - CUE.flop - 0.8) / 1.8, 1);
        const k1 = (0.7 + h1 * 0.25) * sin(h1 * PI);
        if (k1 > 0.05) {
          at(
            dogX + 4 + sin(h1 * 5) * 6,
            road(dogX) - 46 - h1 * 48,
            () => glyph(4, C.coral),
            0,
            k1,
          );
        }
        if (s >= CUE.bothPet) {
          const h2 = wrap((s - CUE.bothPet) / 1.9, 1);
          const k2 = (0.75 + h2 * 0.25) * sin(h2 * PI);
          if (k2 > 0.05) {
            at(
              dogX - 10 + cos(h2 * 5) * 6,
              road(dogX) - 50 - h2 * 52,
              () => glyph(4, C.coral),
              0,
              k2,
            );
          }
        }
      } else if (s >= CUE.stroll + 0.4 && s < CUE.gone - 1) {
        pen.seed = 41480;
        const hw = wrap((s - CUE.stroll - 0.4) / 2.6, 1);
        const kh = 0.65 * sin(hw * PI);
        if (kh > 0.08) {
          const midCoupleX = (partner.x + friend.x) / 2;
          at(
            midCoupleX + sin(hw * 4) * 5,
            road(midCoupleX) - 118 - hw * 28,
            () => glyph(4, C.coral),
            0,
            kh,
          );
        }
      }
    },
  };
};
