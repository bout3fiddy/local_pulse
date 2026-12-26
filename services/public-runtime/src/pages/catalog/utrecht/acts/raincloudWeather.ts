/** The cloud, its rain, the umbrella on its way up, and what is left of them after the POOF. */
import { createFigures } from '@/lib/ink/figures';
import { ease, lerp, pop, rnd } from '@/lib/ink/math';
import { EYE, PUPIL } from '@/lib/ink/palette';
import { oval, type Pen, type Point, type Stroke } from '@/lib/ink/pen';
import type { Stage } from '../stage';
import { mix, phase } from '../timeline';
import type { Moment, Story } from './raincloudStory';

const { sin, cos, exp, PI } = Math;

/** Height of the cloud above the street, and how far it backs off when it gets glared at. */
const CLOUD = 216;
const BACK_OFF = 64;

export function createWeather(pen: Pen, stage: Stage, { script, home }: Story) {
  const { ink, shape, dot, at, palette: C } = pen;
  const { road, anchors } = stage;
  const { brolly, grump, drizzle, glyph } = createFigures(pen);

  const release = script.when('throw', 0.3);
  const hit = script.when('bonk');
  const burst = script.when('poof');
  /** Where it all happens. */
  const bx = anchors.tantrum[0];
  const by = anchors.tantrum[1] - CLOUD - BACK_OFF;
  /** Middle of the umbrella at the moment of impact. */
  const impact: Point = [bx, by + 50];

  const wetness = (s: number) => 1 - phase(s, 0.3, hit);

  function cloud(t: number, p: Moment, s: number) {
    const retreat = ease(phase(s, 0.9, script.when('glare') + 0.5)) * BACK_OFF;
    const giggle = p.beat === 'glare' || p.beat === 'windup' ? sin(t * 34) * 1.6 : 0;
    const cx = p.x + giggle;
    const cy = road(p.x) - CLOUD - retreat + sin(t * 2.1) * 2.4;
    const alarm = ease(phase(s, 0.2, release));
    const squash = phase(s, 0.09, hit);
    // the rain finds the umbrella until there is no umbrella
    const roof = s < script.when('windup') + 0.25 ? 151 : 116;
    drizzle(t, { cx, cy, y: road(p.x), f: p.face, wet: wetness(s), roof, ground: road });
    pen.seed = 36800;
    at(cx, cy - squash * 9, () => grump(t, 1 - alarm), 0, 1.05 + squash * 0.24, 1.05 - squash * 0.4);
  }

  function umbrella(s: number) {
    if (s < release) return;
    const spun = (at: Point, angle: number, size = 1) => {
      pen.seed = 36900;
      pen.at(at[0], at[1], () => pen.at(0, 36, brolly), angle, size);
    };
    if (s < burst) {
      const u = phase(s, hit - release, release);
      const from: Point = [bx - home * 16, anchors.tantrum[1] - 162];
      spun(mix(from, impact, u), -home * (1 - u) * PI * 4);
      if (u < 1)
        [-15, 0, 15].forEach((dx, i) =>
          ink([[bx + dx, impact[1] + 62 + i * 6], [bx + dx * 1.1, impact[1] + 92 + (i % 2) * 14]], 2, { a: 0.8 }),
        );
      return;
    }
    // off over the rooftops, getting smaller, until it is one more star
    const u = phase(s, 1.1, burst);
    const far: Point = [bx + home * 96, by - 74];
    if (u < 1) {
      const [x, y] = mix(impact, far, ease(u) * 0.5 + u * 0.5);
      spun([x, y - sin(u * PI) * 26], home * u * 15, lerp(1, 0.08, u ** 0.7));
      return;
    }
    const wink = sin(phase(s, 0.55, burst + 1.1) * PI) * 15;
    if (wink > 0.5)
      [0, PI / 2].forEach((a) =>
        ink(
          [[far[0] - cos(a) * wink, far[1] - sin(a) * wink], [far[0] + cos(a) * wink, far[1] + sin(a) * wink]],
          2.4,
          { c: C.light ? C.ochre : C.yel, j: 0.2 },
        ),
      );
  }

  /** A scrap of cloud. The bigger ones are still wondering what happened. */
  function puff(startled: boolean) {
    shape([[-17, 7], [-22, -2], [-13, -10], [-3, -15], [9, -12], [19, -5], [18, 6], [3, 10]], 2, C.storm, { a: 1, dx: 1, dy: 1, k: 1 });
    if (!startled) return;
    [-5, 6].forEach((x) => {
      shape(oval(x, -4, 4, 5, 8), 1.1, null, { fill: EYE, c: PUPIL, j: 0.2 });
      dot(x, -4, 1.7, PUPIL);
    });
    dot(1, 4.5, 2, PUPIL);
  }

  function poof(s: number) {
    const q = s - burst;
    const hitstop = s >= hit && q < 0;
    if (hitstop || (q >= 0 && q < 0.3)) {
      // the comic-book bang, without the lettering
      const size = hitstop ? 0.5 * phase(s, 0.1, hit) : 0.8 + phase(q, 0.12) * 0.55;
      const bang: Stroke = Array.from({ length: 22 }, (_, i): Point => {
        const a = (i / 22) * PI * 2,
          r = (i % 2 ? 42 : 70 + rnd(i + 900) * 18) * size;
        return [cos(a) * r * 1.15, sin(a) * r * 0.85];
      });
      pen.seed = 37600;
      pen.alpha = 1 - phase(q, 0.12, 0.18);
      at(hitstop ? impact[0] : bx, hitstop ? by + 22 : by, () => shape(bang, 2.4, C.yel, { poly: true, k: 1 }));
      pen.alpha = 1;
    }
    if (q < 0 || q > 1.6) return;
    const spread = 1 - exp(-q * 4.2);
    for (let i = 0; i < 9; i++) {
      const a = (i / 9) * PI * 2 + 0.35,
        far = 30 + rnd(i + 920) * 58;
      pen.seed = 37700 + i * 20;
      const size = (0.7 + rnd(i + 940) * 0.55) * pop(q * 6 + 0.2) * (1 - ease(phase(q, 0.7, 0.7)));
      if (size > 0.03)
        at(
          bx + cos(a) * far * (0.5 + spread),
          by + sin(a) * far * 0.72 * (0.5 + spread) - q * 12,
          () => puff(i % 3 === 0),
          sin(q * 9 + i) * 0.16,
          size,
        );
    }
    for (let i = 0; i < 7; i++) {
      const a = (i / 7) * PI * 2 - 0.2,
        r = 36 + spread * (52 + rnd(i + 960) * 26);
      pen.seed = 37900 + i * 6;
      pen.alpha = 1 - ease(phase(q, 0.6, 0.8));
      at(bx + cos(a) * r * 1.1, by + sin(a) * r * 0.8 + q * q * 26, () => glyph(2, C.yel), q * 5 + i, 0.75 + (i % 3) * 0.2);
    }
    pen.alpha = 1;
  }

  return {
    puddle(p: Moment, s: number) {
      const y = road(p.x);
      pen.seed = 36000;
      pen.alpha = 1 - ease(phase(s, 1.4, hit));
      if (pen.alpha > 0)
        ink([[p.x - 34, y + 2], [p.x - 8, y + 5], [p.x + 18, y + 3], [p.x + 36, y + 5]], 2.6, { c: C.rain, a: 0.8 });
      pen.alpha = 1;
    },
    sky(t: number, p: Moment, s: number) {
      if (s < burst) cloud(t, p, s);
      poof(s);
      umbrella(s);
    },
  };
}
