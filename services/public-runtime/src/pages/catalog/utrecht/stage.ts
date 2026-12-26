import { TAU, clamp, lerp } from '@/lib/ink/math';
import type { Point, Stroke } from '@/lib/ink/pen';

const { sin, cos, min, max, PI } = Math;

/** Where everything stands, in drawing units. The street is at `gy`. */
interface Plan {
  w: number;
  h: number;
  gy: number;
  /** Share of any spare height that goes to the sky. */
  sky: number;
  pillar: number;
  /** Where the passerby stops to look at the posters. */
  look: number;
  lamp: number;
  /** Steps down to the wharf, and the cellar door. */
  st0: number;
  st1: number;
  door: number;
  pair: Point;
  bridge: boolean;
  b0: number;
  b1: number;
  rise: number;
  rail: Point;
  cat: number;
  /** Dom tower position and scale. */
  dom: number;
  domk: number;
  /** x, width, height, lean. */
  gab: [number, number, number, number][];
  mill: Point;
  spire: number;
  moon: Point;
  /** x, y, scale. */
  clouds: [number, number, number][];
  /** How far down the steps the bass player starts, 0..1. */
  bass: number;
  /** Where the cyclist is on the opening frame, and how far they ride off the page between laps. */
  bike: number;
  bikeGap: number;
  boat: number;
  row: number;
  swan: number;
  fish: number[];
  /**
   * The raincoat's story: where they lose their temper, where the coat gets hung, how far from the cat
   * they stand (positive: on its right), and how far into the first walk the opening frame is, 0..1.
   */
  story: { tantrum: number; coat: number; reach: number; opening: number };
}

// Two compositions of the same drawing: a wide frieze, and an upright page with more sky and deeper water.
// Wall, water and roofline are generated out to xl/xr/yb, so they always reach the edges of the screen.
const WIDE: Plan = {
  w: 1190,
  h: 612,
  gy: 334,
  sky: 0.52,
  pillar: 190,
  look: 132,
  lamp: 306,
  st0: 356,
  st1: 476,
  door: 574,
  pair: [668, 728],
  bridge: true,
  b0: 752,
  b1: 1090,
  rise: 50,
  rail: [770, 1072],
  cat: 842,
  dom: 668,
  domk: 1,
  gab: [[536, 84, 168, -0.03], [716, 64, 122, 0.035]],
  mill: [446, 1.3],
  spire: 905,
  moon: [968, 74],
  clouds: [[250, 92, 1], [820, 40, 0.7]],
  bass: 0.42,
  bike: 948,
  bikeGap: 420,
  boat: 880,
  row: 300,
  swan: 92,
  fish: [494, 1010, 1140, 770],
  story: { tantrum: 1052, coat: 1016, reach: 68, opening: 0.55 },
};
const TALL: Plan = {
  w: 500,
  h: 860,
  gy: 430,
  sky: 0.4,
  pillar: 116,
  look: 54,
  lamp: 344,
  st0: 170,
  st1: 252,
  door: 302,
  pair: [386, 440],
  bridge: false,
  b0: 1e6,
  b1: 1e6 + 1,
  rise: 0,
  rail: [304, 1e4],
  cat: 446,
  dom: 306,
  domk: 1.28,
  gab: [[176, 78, 152, -0.035], [360, 58, 108, 0.04]],
  mill: [442, 1.02],
  spire: 34,
  moon: [424, 62],
  clouds: [[96, 104, 1], [330, 40, 0.72]],
  bass: 0.62,
  bike: 440,
  bikeGap: 2900,
  boat: 170,
  row: 262,
  swan: 118,
  fish: [404, 90, 300, 440],
  story: { tantrum: 292, coat: 326, reach: -82, opening: 0.96 },
};

/** Height of the railing above the street. */
const RAILING = 31;

/** Below this width/height ratio the upright composition takes over. */
export const isUpright = (width: number, height: number) => width / height < 0.9;

export type Stage = ReturnType<typeof createStage>;

/** Fit the drawing to a viewport of `width` x `height` on a sheet that is `sheetHeight` tall. */
export function createStage(width: number, height: number, sheetHeight: number) {
  const plan = isUpright(width, height) ? TALL : WIDE;
  const scale = min(height / plan.h, width / plan.w);
  /** Spare sky above the opening view, in pixels: this is where the name gets written. */
  const lift = height * 0.12;
  const originX = (width - plan.w * scale) / 2;
  const top = max(0, height - plan.h * scale) * plan.sky;
  /** Visible edges in drawing units; `yw` is where the water finally gives up. */
  const xl = -originX / scale;
  const xr = xl + width / scale;
  const yt = -top / scale;
  const yb = yt + height / scale;
  const yw = yt + (sheetHeight - lift) / scale;
  /** The wharf, one flight of steps below the street. */
  const WY = plan.gy + 142;
  const depth = yb - WY;
  /** Lanes on the water, measured down from the wharf. */
  const lanes = plan.bridge
    ? { boat: 70, row: max(108, depth * 0.63), swan: 62, swanScale: 0.76, fish: max(96, depth * 0.7) }
    : { boat: 78, row: max(182, depth * 0.55), swan: depth * 0.86, swanScale: 1.05, fish: depth * 0.84 };

  /** Height of the street at x: flat, except over the bridge. */
  const road = (x: number) => {
    const u = (x - plan.b0) / (plan.b1 - plan.b0);
    return u <= 0 || u >= 1 ? plan.gy : plan.gy - plan.rise * (0.5 - 0.5 * cos(u * TAU));
  };
  const roadline = (a: number, b: number, dy = 0, n = 26): Stroke =>
    Array.from({ length: n + 1 }, (_, i): Point => {
      const x = lerp(a, b, i / n);
      return [x, road(x) + dy];
    });
  const doorway = (e = 0): Stroke => {
    const r = 41 + e;
    const y = WY - 60;
    const arch = Array.from({ length: 13 }, (_, i): Point => {
      const a = PI + (i / 12) * PI;
      return [plan.door + cos(a) * r, y + sin(a) * (r + 2)];
    });
    return [[plan.door - r, WY], ...arch, [plan.door + r, WY]];
  };

  /** Named places, for acts that want to meet each other. Points are where the feet go. */
  const anchors = {
    streetY: plan.gy,
    wharfY: WY,
    /** Top edge of the canal. */
    waterY: WY + 20,
    posterPillar: [plan.pillar, plan.gy] as Point,
    /** Where one stands to read the posters. */
    posterGaze: [plan.look, plan.gy] as Point,
    lampPost: [plan.lamp, plan.gy] as Point,
    stepsTop: [plan.st0, plan.gy] as Point,
    stepsFoot: [plan.st1 + 10, WY] as Point,
    cellarDoor: [plan.door, WY] as Point,
    /** Top of the railing, where the cat sits. */
    bridgeRailingCat: [plan.cat, road(plan.cat) - RAILING] as Point,
    /** Arm's length from the cat. */
    besideCat: [plan.cat + plan.story.reach, road(plan.cat + plan.story.reach)] as Point,
    /** Top of the railing, where coats get hung. */
    coatRail: [plan.story.coat, road(plan.story.coat) - RAILING] as Point,
    /** Where the raincoat has had enough. */
    tantrum: [plan.story.tantrum, road(plan.story.tantrum)] as Point,
  };

  return {
    plan,
    anchors,
    width,
    height,
    scale,
    lift,
    originX,
    originY: top + lift,
    xl,
    xr,
    yt,
    yb,
    yw,
    lanes,
    /** Pen weight that stays legible when the drawing shrinks. */
    heft: clamp(0.92 / scale, 0.95, 1.3),
    road,
    roadline,
    doorway,
  };
}
