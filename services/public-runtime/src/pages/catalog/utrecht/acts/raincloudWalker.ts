/**
 * Somebody it always rains on has finally had enough: the umbrella goes up, the cloud goes POOF,
 * the raincoat comes off, and the cat on the bridge gets petted.
 *
 * The script is in raincloudStory.ts and the cloud in raincloudWeather.ts; this is the acting.
 */
import { createFigures, type SoggyPose } from '@/lib/ink/figures';
import { ease, lerp, pop, wrap } from '@/lib/ink/math';
import type { Point } from '@/lib/ink/pen';
import { mix, phase } from '../timeline';
import { petting, raincloudStory, type Moment } from './raincloudStory';
import { createWeather } from './raincloudWeather';
import type { Act } from './types';

const { sin, cos, abs, exp, PI } = Math;

/** Height of the hip above the feet, which is where a pose is measured from. */
const HIP = 32;

const turn = ([x, y]: Point, a: number): Point => [x * cos(a) - y * sin(a), x * sin(a) + y * cos(a)];

export const raincloudWalker: Act = (pen, stage) => {
  const { ink, at } = pen;
  const { road, anchors } = stage;
  const { soggy, slicker, glyph } = createFigures(pen);
  const story = raincloudStory(stage);
  const { script } = story;
  const weather = createWeather(pen, stage, story);

  const slopeAt = (x: number) => (road(x + 12) - road(x - 12)) / 24;

  /** Where a spot in the scene is for somebody standing at `p`: hands are posed from the hip. */
  function fromHip(p: Moment, lean: number, [x, y]: Point): Point {
    const [dx, dy] = turn([x - p.x, y - road(p.x)], -slopeAt(p.x) / 2);
    return turn([dx * p.face, dy + HIP], -lean);
  }

  /** One pose per beat. `tall` stretches (above 1) or squashes (below 1) the whole figure, `hop` lifts it. */
  function pose(p: Moment, s: number): SoggyPose & { tall?: number; hop?: number } {
    const { u } = p;
    const dry = { umbrella: false, coat: false, brow: 2, ey: 0, tilt: 0.05 } as const;
    switch (p.beat) {
      case 'trudge':
        return {};
      case 'glare':
        // looks up slowly, then starts to shake
        return { tilt: lerp(0.2, -0.34, ease(p.s / 0.6)), ey: -2.6, brow: -4, lean: 0.05 + sin(p.s * 46) * 0.025 * u };
      case 'windup': {
        const k = ease(u / 0.75);
        return {
          tilt: -0.3, ey: -2.6, brow: -5,
          lean: lerp(0.05, -0.34, k),
          front: mix([17, -28], [-24, -26], k),
          back: mix([-17, -8], [20, -44], k),
          umbrella: lerp(-0.2, -0.6, k),
          tall: lerp(1, 0.84, k),
        };
      }
      case 'throw': {
        const k = ease(u / 0.3);
        return {
          tilt: -0.3, ey: -2.6, brow: -4, open: true,
          lean: lerp(-0.34, 0.16, k),
          front: mix([-24, -26], [30, -92], k),
          back: mix([20, -44], [-24, -14], k),
          umbrella: u < 0.3 ? lerp(-0.6, 0.3, k) : false,
          hop: sin(phase(u, 0.8, 0.2) * PI) * 13,
          tall: lerp(0.84, 1.16, k),
        };
      }
      case 'bonk':
        return { umbrella: false, tilt: -0.36, ey: -2.8, brow: 4, front: [30, -92], back: [-24, -14], lean: 0.1, tall: 1.06 };
      case 'poof': {
        const k = ease(phase(p.s, 0.6, 0.7));
        return {
          umbrella: false, open: p.s < 1.2, brow: 6, ey: lerp(-2.8, 0, k),
          tilt: lerp(-0.36, 0, k),
          lean: lerp(-0.16, 0.03, k),
          front: mix([30, -88], [17, -12], k),
          back: mix([-26, -40], [-17, -8], k),
        };
      }
      case 'relief': {
        // two happy bounces, landing softly
        const air = abs(sin(u * PI * 2));
        return {
          umbrella: false, shut: true, open: true, brow: 5, tilt: -0.16,
          hop: air * 20,
          front: [30, -48 - air * 40],
          back: [-32, -44 - air * 36],
          tall: 0.9 + air * 0.2,
        };
      }
      case 'shrug':
        // shimmy, shimmy, and out
        return u < 0.52
          ? { umbrella: false, shut: true, brow: 0, tilt: sin(p.s * 17) * 0.14, lean: sin(p.s * 17 + 1) * 0.16, front: [9, -36], back: [-11, -36], tall: 1 + sin(p.s * 34) * 0.05 }
          : { ...dry, coat: 0.5 * cos(p.s * 9) * exp((0.52 - u) * 4), back: [-27, -42], front: [21, -40], brow: 4, open: true, tilt: -0.1, tall: 1 + 0.14 * exp((0.52 - u) * 12) };
      case 'toss': {
        const k = ease(phase(p.s, 0.2, 0.08));
        return { ...dry, coat: p.s < 0.1 ? 0.3 : false, back: mix([-27, -42], [-15, -8], k), front: mix([21, -40], [24, -34], k), lean: lerp(-0.1, 0.14, k) };
      }
      case 'approach':
        return { ...dry, stride: 15, front: [13 + sin(p.dist / 9) * 9, -10], back: [-13 - sin(p.dist / 9) * 9, -9] };
      case 'pet': {
        // face to face they stay upright, or that nose ends up in the fur
        const facing = story.home < 0;
        const lean = (facing ? 0.06 : 0.2) * ease(p.s / 0.5) * (1 - ease(phase(p.s, 0.4, 4)));
        const { petStroke } = petting(story, s);
        // from between the ears down the back, or along the cheek when they meet face to face
        const [from, to]: [Point, Point] = facing ? [[-19, -46], [-2, -56]] : [[-4, -59], [19, -44]];
        const [cx, cy] = anchors.bridgeRailingCat;
        const [dx, dy] = mix(from, to, petStroke);
        const there = ease(phase(p.s, 0.45)) * (1 - ease(phase(p.s, 0.35, 4.05)));
        return { ...dry, shut: p.s > 0.9 && p.s < 3.9, tilt: (facing ? -0.06 : 0.12) + petStroke * 0.08, lean, front: mix([15, -10], fromHip(p, lean, [cx + dx, cy + dy]), there), back: [-15, -9] };
      }
      case 'thanks':
        return { ...dry, open: true, brow: 5, back: [-30 + sin(p.s * 26) * 7, -66], hop: sin(u * PI) * 7 };
      case 'collect':
        return { ...dry, stride: 15, shut: true, front: [13 + sin(p.dist / 9) * 9, -10], back: [-13 - sin(p.dist / 9) * 9, -9] };
      case 'grab':
        return u < 0.5
          ? { ...dry, tilt: 0.25, lean: 0.14, front: [14, -16] }
          : { ...dry, coat: 0.5, front: [13, -10], back: [-13, -44] };
      case 'stroll':
        // coat over the shoulder, whistling
        return { ...dry, coat: 0.22 + sin(p.dist / 9) * 0.1, stride: 16, shut: true, brow: 4, tilt: -0.1, back: [-13, -44], front: [15 + sin(p.dist / 9) * 8, -10], hop: abs(sin((p.dist * PI) / 29)) * 4 };
    }
  }

  function person(t: number, p: Moment, s: number) {
    const { tall = 1, hop = 0, ...o } = pose(p, s);
    const strides = { trudge: 20, approach: 29, collect: 29, stroll: 29 }[p.beat as string];
    pen.seed = 36100;
    at(
      p.x,
      road(p.x) - hop,
      () => soggy(t, strides ? (p.dist * PI) / strides : PI, o),
      slopeAt(p.x) / 2,
      p.face * (2 - tall),
      tall,
    );
  }

  /** The raincoat between hands: over the head, onto the railing, and waiting there. */
  function coat(t: number, s: number, bikeX: number) {
    const thrown = script.when('toss') + 0.1;
    if (s < thrown || s >= script.when('grab', 0.5)) return;
    const [x0, y0] = anchors.tantrum;
    const [x1, y1] = anchors.coatRail;
    const u = phase(s, 0.5, thrown);
    const hung = s - thrown - 0.5;
    const breeze = phase(110 - abs(bikeX - x1), 110);
    const swing = hung < 0 ? (1 - u) * 5 * story.home : sin(hung * 10) * 0.4 * exp(-hung * 3) + sin(t * 15) * 0.16 * breeze;
    pen.seed = 36500;
    at(
      lerp(x0 + story.home * 22, x1, u),
      lerp(y0 - 74, y1, u) - sin(u * PI) * 46,
      slicker,
      swing,
      1,
      // slaps down flat, then settles just above the street
      hung < 0 ? 1 : 0.6 + 0.2 * pop(hung * 3),
    );
  }

  /** Lines that go with a coat coming off, and a tune for the way home. */
  function flourishes(t: number, p: Moment) {
    const x = p.x;
    const y = road(p.x);
    const { yel, ochre, light, ink: line } = pen.palette;
    if (p.beat === 'shrug' && p.u >= 0.52) {
      const u = phase(p.u, 0.2, 0.52);
      pen.seed = 36600;
      for (let i = 0; i < 9 && u < 1; i++) {
        const a = -PI * (0.02 + i * 0.12),
          r = 62 + u * 26;
        ink(
          [[x + cos(a) * r, y - 58 + sin(a) * r], [x + cos(a) * (r + 13), y - 58 + sin(a) * (r + 13)]],
          2.4,
          { c: light ? ochre : yel, a: 1 - u },
        );
      }
    }
    if (p.beat !== 'stroll') return;
    for (let i = 0; i < 2; i++) {
      const u = wrap(t * 0.8 + i / 2, 1);
      pen.seed = 36650 + i * 10;
      pen.alpha = 1 - ease(phase(u, 0.4, 0.6));
      at(x + p.face * (36 - u * 34), y - 112 - u * 46, () => glyph(i, line), sin(t * 4 + i) * 0.25, 0.8 * pop(u * 5));
      pen.alpha = 1;
    }
  }

  return {
    signal(t, signals) {
      Object.assign(signals, petting(story, story.clock(t)));
    },
    draw(t, { bikeX }) {
      const s = story.clock(t);
      const p = script.at(s);
      if (!p) return;
      weather.puddle(p, s);
      coat(t, s, bikeX);
      person(t, p, s);
      weather.sky(t, p, s);
      flourishes(t, p);
    },
  };
};
