/**
 * One partner emerges from the glowing canal-side party cellar and climbs the wharf stairs
 * up to the street, where a red-haired walker and a Kooikerhondje arrive from the left.
 * The dog spots them at the top of the stairs, lets out two happy barks with a wagging tail,
 * zooms over super fast and flops down for pets; both stop to pet her, then all three
 * walk off together holding hands.
 */
import { createFigures } from '@/lib/ink/figures';
import { clamp, ease, lerp, pop, wrap } from '@/lib/ink/math';
import { EYE, FEATHER, PUPIL } from '@/lib/ink/palette';
import { oval, type Point } from '@/lib/ink/pen';
import { phase } from '../timeline';
import { throughDoor } from './cellarDoor';
import type { Act } from './types';

const { sin, cos, abs, max, PI } = Math;

/** Seconds per full reunion loop (prime relative to other street loops). */
const LOOP = 29;
/** Shift so OPENING (t = 9) lands squarely in the warm both-petting moment. */
const OFFSET = 2.0;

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
  const meetX = plan.bridge ? 548 : 244;
  const enterL = xl - 90;
  const exitR = xr + 120;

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
            { a: 1, dx: 0.4, dy: 0.4, k: 1 },
          );
          shape(
            [[10, -5], [24, -4], [25, 0], [10, 0]],
            1.6,
            FEATHER,
            { a: 1, dx: 0.4, dy: 0.4, k: 1 },
          );
        } else {
          const stride = p.runPhase !== null ? gallop * (8 + p.excited * 9) : 0;
          const liftB = p.runPhase !== null ? max(0, -gallop) * (5 + p.excited * 6) : 0;
          const liftF = p.runPhase !== null ? max(0, gallop) * (5 + p.excited * 6) : 0;
          ink([[-10, -14 + drop], [-12 - stride * 0.6, -liftB]], 3.6, { blunt: true, c: FEATHER });
          ink([[-10, -14 + drop], [-12 - stride * 0.6, -liftB]], 1.4);
          ink([[10, -14 + drop], [12 + stride * 0.6, -liftF]], 3.6, { blunt: true, c: FEATHER });
          ink([[10, -14 + drop], [12 + stride * 0.6, -liftF]], 1.4);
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

        // Chestnut-ochre saddle patch
        blot(
          [[-12, -23 + drop], [2, -24 + drop], [5, -16 + drop], [-8, -15 + drop]],
          C.ochre,
          0.95,
        );

        // Tan harness around chest
        ink([[5, -24 + drop], [9, -15 + drop], [6, -9 + drop * 0.7]], 2.8, { c: C.ochre });
        ink([[10, -21 + drop], [17, -15 + drop]], 2.4, { c: C.ochre });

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
              { a: 1, dx: 0.5, dy: 0.4, k: 1 },
            );
            blot([[-5, -11], [5, -11], [7, -4], [-3, -3]], C.ochre, 0.92);
            const earBounce =
              (p.runPhase !== null ? abs(gallop) * 6 * (0.4 + p.excited * 0.6) : 0) +
              p.bark * 4;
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
                a: 1,
                dx: 0,
                dy: 0,
                k: 1,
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
            shape([[-11, -38], [-15, -47], [-4, -42]], 1.6, C.storm);
            shape([[8, -38], [13, -46], [4, -41]], 1.6, C.storm);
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

            // Head + rich coppery-red shoulder-length hair + bangs + perched sunglasses
            at(3, -47, () => {
              shape(
                [[-17, -26], [-21, -6], [-16, 10], [-6, 12], [-7, -20]],
                1.8,
                C.coral,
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
              shape(
                [[-13, -34], [-2, -43], [11, -39], [14, -30], [5, -31], [-5, -28], [-11, -10], [-16, -12]],
                1.7,
                C.coral,
                { a: 1, dx: 0.4, dy: 0.3, k: 1 },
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
              { dx: -1.5, dy: 1 },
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
                1.8,
                '#2e2824',
                { a: 1, dx: 0, dy: 0, k: 1 },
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
                1.8,
                '#2e2824',
                { a: 1, dx: 0, dy: 0, k: 1 },
              );
              // Messy wavy tufts & texture on top
              ink([[-12, -46], [-15, -53]], 2.0);
              ink([[-2, -49], [0, -56]], 2.0);
              ink([[7, -46], [11, -52]], 1.9);
              ink([[-12, -36], [-3, -40], [6, -37]], 1.1, { a: 0.45 });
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

  return {
    draw(t) {
      const s = wrap(t + OFFSET, LOOP);
      if (s > 26.0) return;

      // Timeline windows (seconds inside LOOP):
      // 0.0 - 0.9  emerge: steps out of the glowing canal-side party cellar doorway
      // 0.9 - 2.0  wharf: walks left along the wharf to the foot of the stairs
      // 2.0 - 4.4  stairs: climbs up the wharf stairs onto the street
      // 4.4 - 5.0  arrive: steps into meeting spot at the top of the stairs
      // 5.0 - 6.0  bark: dog spots him, wags furiously, lets out two happy barks!
      // 6.0 - 6.9  zoom: dog rockets super fast across to him with speed lines!
      // 6.9 - 7.9  flop: dog flops down at his feet; he bends down to pet her
      // 7.9 - 9.4  firstPet: he pets her while partner walks over and bends down to join
      // 9.4 - 13.6 bothPet: both pet blissful dog together (t=9 OPENING!)
      // 13.6 - 14.8 standUp: everyone straightens up, dog hops onto her paws
      // 14.8 - 26.0 walkTogether: all three stroll off happily holding hands to the right

      const partnerApproachX = meetX - 126;
      const partnerJoinX = meetX - 58;
      const dogMeetX = meetX + 5;
      const friendMeetX = meetX + 68;

      let partnerX: number;
      let partnerFace: 1 | -1 = 1;
      let partnerPose: WalkerPose;

      let friendX: number;
      let friendY: number | undefined;
      let friendInDoor = false;
      let friendFace: 1 | -1 = -1;
      let friendPose: WalkerPose;

      let dogX: number;
      let dogFace: 1 | -1 = 1;
      let dogPose: DogPose;

      if (s < 5.0) {
        const u = s / 5.0;
        const spot = phase(s, 0.7, 4.2);
        partnerX = lerp(enterL, partnerApproachX, u);
        dogX = partnerX + 46 + spot * 10;

        if (s < 0.9) {
          // Stepping out of the glowing party cellar door
          const eu = ease(s / 0.9);
          friendX = lerp(doorX + 18, doorX - 24, eu);
          friendY = wharfY;
          friendInDoor = s < 0.55;
          friendFace = -1;
          friendPose = {
            walkPhase: eu * 6,
            bend: 0,
            petStroke: 0,
            welcome: 0,
            shut: true,
          };
        } else if (s < 2.0) {
          // Walking along the wharf toward the stairs
          const wu = (s - 0.9) / 1.1;
          friendX = lerp(doorX - 24, footX, wu);
          friendY = wharfY;
          friendFace = -1;
          friendPose = {
            walkPhase: 6 + wu * 8,
            bend: 0,
            petStroke: 0,
            welcome: 0,
          };
        } else if (s < 3.9) {
          // Climbing up the wharf stairs onto the street
          const cu = (s - 2.0) / 1.9;
          friendX = lerp(footX, topX, cu);
          friendY = lerp(wharfY, streetY, cu);
          friendFace = -1;
          friendPose = {
            walkPhase: 14 + cu * 16,
            bend: 0.08,
            petStroke: 0,
            welcome: 0,
            hop: abs(sin(cu * PI * 7)) * 3.5,
          };
        } else {
          // Steps out from top of stairs into the open street and turns to face the dog
          const au = ease((s - 3.9) / 1.1);
          friendX = lerp(topX, friendMeetX, au);
          friendFace = friendMeetX >= topX && au < 0.78 ? 1 : -1;
          friendPose = {
            walkPhase: 30 + au * 10,
            bend: 0,
            petStroke: 0,
            welcome: spot * 0.6,
            shut: spot > 0.4,
          };
        }

        partnerPose = {
          walkPhase: u * 26,
          bend: 0,
          petStroke: 0,
          welcome: 0,
          shut: spot > 0.5,
        };
        dogPose = {
          runPhase: u * 34,
          excited: spot,
          bark: 0,
          zoom: 0,
          lie: 0,
          bliss: 0,
          wag: spot,
          hop: spot > 0.2 ? abs(sin(s * 14)) * 4 * spot : 0,
        };
      } else if (s < 6.0) {
        // Happy barks & turbo tail wag!
        const u = (s - 5.0) / 1.0;
        const barkWave = max(0, sin(u * PI * 2));
        partnerX = lerp(partnerApproachX, partnerApproachX + 12, ease(u));
        dogX = partnerApproachX + 56;
        friendX = friendMeetX;

        partnerPose = {
          walkPhase: null,
          bend: 0,
          petStroke: 0,
          welcome: 0,
          shut: barkWave > 0.4,
          tilt: -0.06,
        };
        friendPose = {
          walkPhase: null,
          bend: 0.12,
          petStroke: 0,
          welcome: 0.9,
          shut: barkWave > 0.3,
          hop: barkWave * 4,
        };
        dogPose = {
          runPhase: null,
          excited: 1,
          bark: barkWave,
          zoom: 0,
          lie: 0,
          bliss: 0,
          wag: 1.5,
          hop: barkWave * 9,
        };
      } else if (s < 6.9) {
        // Super-fast zoomie run straight to him!
        const u = (s - 6.0) / 0.9;
        partnerX = lerp(partnerApproachX + 12, partnerJoinX - 24, ease(u));
        dogX = lerp(partnerApproachX + 56, dogMeetX, ease(u));
        friendX = friendMeetX;

        partnerPose = {
          walkPhase: 26 + u * 8,
          bend: 0,
          petStroke: 0,
          welcome: 0,
          shut: true,
          tilt: -0.06,
        };
        friendPose = {
          walkPhase: null,
          bend: ease(phase(u, 0.5, 0.5)) * 0.45,
          petStroke: 0,
          welcome: 1 - phase(u, 0.45, 0.55),
          shut: true,
        };
        dogPose = {
          runPhase: 34 + u * 26,
          excited: 1,
          bark: 0,
          zoom: sin(u * PI),
          lie: 0,
          bliss: 0,
          wag: 1.4,
          hop: abs(sin(u * PI * 3)) * 12,
        };
      } else if (s < 7.9) {
        // Flops down happily at his feet; he bends down to pet her
        const u = (s - 6.9) / 1.0;
        partnerX = lerp(partnerJoinX - 24, partnerJoinX - 16, ease(u));
        dogX = dogMeetX;
        friendX = friendMeetX;

        partnerPose = {
          walkPhase: 34 + u * 2,
          bend: 0,
          petStroke: 0,
          welcome: 0,
          shut: true,
        };
        friendPose = {
          walkPhase: null,
          bend: lerp(0.45, 1, ease(u)),
          petStroke: ease(phase(u, 0.5, 0.5)),
          welcome: 0,
          shut: true,
        };
        dogPose = {
          runPhase: null,
          excited: 1 - ease(u),
          bark: 0,
          zoom: 0,
          lie: ease(u),
          bliss: ease(phase(u, 0.6, 0.4)),
          wag: 1.1,
          hop: sin(phase(u, 0.35) * PI) * 5,
        };
      } else if (s < 9.4) {
        // He pets her while partner walks over and bends down to join
        const u = (s - 7.8) / 1.6;
        const walkU = ease(phase(u, 0.65));
        const bendU = ease(phase(u, 0.45, 0.55));
        partnerX = lerp(partnerJoinX - 16, partnerJoinX, walkU);
        dogX = dogMeetX;
        friendX = friendMeetX;

        partnerPose = {
          walkPhase: u < 0.65 ? 36 + walkU * 4 : null,
          bend: bendU,
          petStroke: bendU * 0.5,
          welcome: 0,
          shut: true,
        };
        friendPose = {
          walkPhase: null,
          bend: 1,
          petStroke: (s - 7.8) * 1.6,
          welcome: 0,
          shut: true,
        };
        dogPose = {
          runPhase: null,
          excited: 0,
          bark: 0,
          zoom: 0,
          lie: 1,
          bliss: 1,
          wag: 1.0,
          hop: 0,
        };
      } else if (s < 13.6) {
        // Both pet blissful dog together!
        const petT = s - 9.4;
        partnerX = partnerJoinX;
        dogX = dogMeetX;
        friendX = friendMeetX;

        partnerPose = {
          walkPhase: null,
          bend: 1,
          petStroke: petT * 1.5,
          welcome: 0,
          shut: petT > 0.3 && petT < 3.9,
        };
        friendPose = {
          walkPhase: null,
          bend: 1,
          petStroke: petT * 1.5 + 0.7,
          welcome: 0,
          shut: petT > 0.2 && petT < 3.9,
        };
        dogPose = {
          runPhase: null,
          excited: 0,
          bark: 0,
          zoom: 0,
          lie: 1,
          bliss: 1,
          wag: 1.1,
          hop: 0,
        };
      } else if (s < 14.8) {
        // Everyone stands up together, dog hops back onto her paws
        const u = (s - 13.6) / 1.2;
        const up = ease(u);
        partnerX = partnerJoinX;
        dogX = lerp(dogMeetX, dogMeetX + 12, up);
        friendX = friendMeetX;
        friendFace = u < 0.6 ? -1 : 1;

        partnerPose = {
          walkPhase: null,
          bend: 1 - up,
          petStroke: 0,
          welcome: 0,
          shut: true,
        };
        friendPose = {
          walkPhase: null,
          bend: 1 - up,
          petStroke: 0,
          welcome: 0,
          shut: true,
        };
        dogPose = {
          runPhase: null,
          excited: 0.4,
          bark: 0,
          zoom: 0,
          lie: 1 - up,
          bliss: 1 - up,
          wag: 0.9,
          hop: sin(phase(u, 0.5, 0.3) * PI) * 8,
        };
      } else {
        // Walk off together to the right: holding hands, smiling & chatting happily, dog trotting ahead
        const u = (s - 14.8) / 10.7;
        const baseX = lerp(meetX, exitR, u);
        const chatBeat = sin((s - 14.8) * 2.2);
        const laughing = chatBeat > 0.35;
        partnerX = baseX - 18;
        friendX = baseX + 18;
        dogX = baseX + 70;
        partnerFace = 1;
        friendFace = 1;
        dogFace = 1;

        partnerPose = {
          walkPhase: u * 48,
          bend: 0,
          petStroke: 0,
          welcome: 0,
          holdHands: true,
          shut: laughing,
          tilt: laughing ? 0.08 : -0.04,
          hop: laughing ? abs(sin(s * 7)) * 2.2 : 0,
        };
        friendPose = {
          walkPhase: u * 48,
          bend: 0,
          petStroke: 0,
          welcome: 0,
          holdHands: true,
          shut: laughing,
          tilt: laughing ? -0.1 : -0.03,
          hop: laughing ? abs(sin(s * 7 + 0.6)) * 2.2 : 0,
        };
        dogPose = {
          runPhase: u * 64,
          excited: 0.35,
          bark: 0,
          zoom: 0,
          lie: 0,
          bliss: 0,
          wag: 0.75,
          hop: abs(sin(u * 48)) * 2.5,
        };
      }

      // Draw back-to-front: partner on right (clipped to doorway while emerging), red-haired walker, leash, dog, sparkles & hearts
      if (friendInDoor) {
        throughDoor(pen, stage, () => drawFriend(t, friendX, friendFace, friendPose, friendY));
      } else {
        drawFriend(t, friendX, friendFace, friendPose, friendY);
      }
      const leashHand = drawPartner(t, partnerX, partnerFace, partnerPose);

      // Curved leash from walker's hand to dog's harness
      pen.seed = 41400;
      const harnessX = dogX + 8 * dogFace;
      const harnessY = road(dogX) - dogPose.hop - 18 + dogPose.lie * 10;
      const slack = s >= 5.9 && s < 6.8 ? 3 : 18;
      const midX = (leashHand[0] + harnessX) / 2;
      const midY = max(leashHand[1], harnessY) + slack;
      ink([leashHand, [midX, midY], [harnessX, harnessY]], 1.4, { a: 0.72, j: 0.4 });

      drawDog(t, dogX, dogFace, dogPose);

      // Excited sparkle when dog spots him and barks
      if (s >= 4.2 && s < 6.4) {
        const u = clamp((s - 4.2) / 0.5);
        const fade = 1 - phase(s, 0.5, 5.9);
        const k = 0.75 * u * fade;
        if (k > 0.05) {
          pen.seed = 41420;
          at(dogX + 8, road(dogX) - 56 - pop(u) * 8, () => glyph(2, C.yel), 0, k);
        }
      }

      // Floating coral hearts while petting — and a gentle little heart as they stroll off holding hands
      if (s >= 8.0 && s < 13.8) {
        pen.seed = 41450;
        const h1 = wrap((s - 8.0) / 1.8, 1);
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
        if (s >= 9.6) {
          const h2 = wrap((s - 9.6) / 1.9, 1);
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
      } else if (s >= 15.2 && s < 24.5) {
        pen.seed = 41480;
        const hw = wrap((s - 15.2) / 2.6, 1);
        const kh = 0.65 * sin(hw * PI);
        if (kh > 0.08) {
          const midCoupleX = (partnerX + friendX) / 2;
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
