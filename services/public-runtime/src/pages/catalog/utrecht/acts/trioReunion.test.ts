import { describe, expect, it } from 'vitest';
import { INK_PALETTES } from '@/lib/ink/palette';
import { createPen } from '@/lib/ink/pen';
import { quiet } from '../signals';
import { createStage } from '../stage';
import { OPENING } from '../timeline';
import { trioReunion } from './trioReunion';

const context = () => new Proxy({}, { get: () => () => {}, set: () => true }) as CanvasRenderingContext2D;

/** The seed each of them is drawn with. */
const DOG = 41100;
const PARTNER = 41200;
const CLIMBER = 41300;
const STEP = 1 / 30;

describe.each([
  ['wide', 1440, 900],
  ['upright', 390, 844],
])('reunion on the %s stage', (_name, width, height) => {
  const stage = createStage(width, height, height * 1.42);
  const pen = createPen(context(), INK_PALETTES.dark);
  const [topX, streetY] = stage.anchors.stepsTop;

  // Whoever is placed on the page (not a part of a body) right after their seed is set
  let placed = new Map<number, { x: number; y: number; face: number }>();
  const at = pen.at;
  let depth = 0;
  pen.at = (x, y, draw, rotation, sx = 1, sy) => {
    if (depth === 0 && !placed.has(pen.seed)) placed.set(pen.seed, { x, y, face: Math.sign(sx) });
    depth++;
    at(x, y, draw, rotation, sx, sy);
    depth--;
  };
  const act = trioReunion(pen, stage);
  const cast = (t: number) => {
    placed = new Map();
    act.draw(t, quiet());
    return { climber: placed.get(CLIMBER), partner: placed.get(PARTNER), dog: placed.get(DOG) };
  };

  // The first full reunion after the opening frame: from an empty stage to an empty stage
  let start = OPENING;
  while (cast(start).climber) start += STEP;
  while (!cast(start).climber) start += STEP;
  const frames: { climber: { x: number; y: number; face: number }; partner: { x: number }; dog: { x: number } }[] = [];
  for (let t = start; ; t += STEP) {
    const { climber, partner, dog } = cast(t);
    if (!climber || !partner || !dog) break;
    frames.push({ climber, partner, dog });
  }
  /** The partner has come to stand hand in hand with him: only now may anybody go right. */
  const leaving = frames.findIndex(({ climber, partner }) => climber.x - partner.x < 40);

  it('climbs to the top of the stairs and never turns or steps right before they leave', () => {
    expect(leaving).toBeGreaterThan(0);
    const before = frames.slice(0, leaving);
    before.slice(1).forEach(({ climber }, i) => expect(climber.x).toBeLessThanOrEqual(before[i].climber.x + 1e-6));
    // Until the petting is over there are at least two arm's lengths between them, and he looks their way
    const apart = before.filter(({ climber, partner }) => climber.x - partner.x > 120);
    expect(apart.every(({ climber }) => climber.face < 0)).toBe(true);
  });

  it('is met right there, by the dog and then the partner, both from the left', () => {
    const { climber, partner, dog } = frames[leaving];
    expect(Math.abs(climber.x - topX)).toBeLessThanOrEqual(10);
    expect(climber.y).toBeGreaterThan(streetY - 10);
    expect(climber.x - dog.x).toBeGreaterThan(0);
    expect(climber.x - dog.x).toBeLessThan(70);
    expect(climber.x - partner.x).toBeGreaterThan(0);
  });

  it('nobody jumps from one beat to the next', () => {
    frames.slice(1).forEach((frame, i) => {
      (['climber', 'partner', 'dog'] as const).forEach((who) => {
        expect(Math.abs(frame[who].x - frames[i][who].x), `${who} at frame ${i}`).toBeLessThan(9);
      });
    });
  });
});
