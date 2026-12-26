/** One small landmark per city, to stand beside its name. Drawn at about twice the size it is shown. */
import { PUPIL } from './palette';
import { oval, type Pen, type Stroke } from './pen';
import type { Vignette } from './vignettes';

/** The colour goes in only slightly out of register: there is little room for sloppiness at this size. */
const SNUG = { dx: 1.6, dy: 1.2, k: 0.98, r: 0.8, j: 0.7 };
const FLAT = { ...SNUG, poly: true };

/** Utrecht: the Dom tower. */
function dom({ ink, shape, blot, palette: C }: Pen) {
  shape([[13, 116], [14, 80], [49, 79], [50, 116]], 2.8, C.ochre, FLAT);
  shape([[18, 80], [18.5, 50], [45, 49.5], [45.5, 79]], 2.8, C.ochre, FLAT);
  // the open lantern: you can see right through it
  shape([[23, 50], [24.5, 27], [39, 27], [40.5, 49.5]], 2.6, C.paper, FLAT);
  [28.6, 35].forEach((x) => ink([[x, 31], [x, 46]], 2, { blunt: true, j: 0.2 }));
  shape([[22, 28], [27, 17], [31.5, 4], [36.5, 17], [42, 27.5]], 2.6, C.coral, FLAT);
  blot([[25, 116], [25, 102], [31.5, 95], [38, 102], [37.5, 116]]);
  [26, 37.5].forEach((x) => ink([[x, 56], [x + 0.4, 72]], 3.2, { blunt: true, j: 0.3 }));
  ink([[2, 117], [31, 115.5], [62, 117.5]], 2.8);
}

/** A wheel you can see through. */
function wheel({ ink, dot }: Pen, x: number, y: number, r: number) {
  ink(oval(x, y, r, r, 10), 2.8, { closed: true, j: 0.6 });
  for (let i = 0; i < 4; i++) {
    const a = 0.3 + (i * Math.PI) / 4;
    const [dx, dy] = [Math.cos(a) * (r - 1), Math.sin(a) * (r - 1)];
    ink([[x - dx, y - dy], [x + dx, y + dy]], 1.2, { j: 0.3 });
  }
  dot(x, y, 2.4);
}

/** Amsterdam: a canal house that has seen better foundations, and the front half of a bike. */
function canalHouse(pen: Pen) {
  const { ink, shape, blot, palette: C } = pen;
  const front: Stroke = [
    [13, 108], [6, 42], [14, 41], [13, 30], [21, 29], [20, 18], [36, 16], [38, 27], [46, 26], [48, 37], [56, 36], [58, 108],
  ];
  shape(front, 3, C.coral, FLAT);
  ink([[28, 17], [27, 8], [35, 7]], 2.4, { poly: true });
  shape([[24, 28], [34, 27], [35, 37], [25, 38]], 2, C.yel, FLAT);
  shape([[15, 50], [27, 49], [28, 65], [17, 66]], 2, C.yel, FLAT);
  shape([[36, 48], [48, 47], [49, 63], [37, 64]], 2, C.yel, FLAT);
  blot([[21, 108], [20, 80], [33, 79], [34, 108]]);
  ink([[2, 109], [50, 108], [104, 110]], 2.8);
  wheel(pen, 80, 91, 17);
  ink([[80, 91], [73, 60]], 3, { blunt: true });
  ink([[81, 57], [73, 59], [66, 55]], 3);
  ink([[75, 68], [58, 73]], 3, { blunt: true });
}

/** Rotterdam: the Erasmus bridge, kink and all. */
function erasmus({ ink, shape, palette: C }: Pen) {
  [[60, 12, 114, 73], [59, 20, 101, 73], [57, 29, 88, 73], [55, 39, 76, 73]].forEach(([x0, y0, x1, y1]) =>
    ink([[x0, y0], [x1, y1]], 1.5, { j: 0.3 }),
  );
  ink([[56, 10], [18, 74]], 3, { j: 0.4 });
  shape([[55, 5], [62, 6], [52, 43], [66, 78], [56, 78], [44, 44]], 2.8, C.teal, FLAT);
  ink([[2, 77], [58, 73], [120, 76]], 4.4, { j: 0.5 });
  ink([[6, 89], [22, 86], [40, 90], [58, 87]], 2.6, { c: C.teal });
  ink([[68, 91], [84, 87], [100, 91], [115, 88]], 2.6, { c: C.teal });
}

/** London: the double-decker. */
function bus({ ink, shape, dot, palette: C }: Pen) {
  shape([[8, 14], [14, 7], [98, 5], [106, 12], [108, 77], [7, 79]], 3, C.coral, FLAT);
  [14, 37, 60].forEach((x) => shape([[x, 17], [x + 18, 16], [x + 18, 32], [x, 33]], 2, C.yel, FLAT));
  shape([[83, 16], [100, 15], [102, 31], [83, 32]], 2, C.yel, FLAT);
  ink([[8, 42], [58, 40], [107, 41]], 2.4);
  [14, 37].forEach((x) => shape([[x, 49], [x + 18, 48], [x + 18, 63], [x, 64]], 2, C.yel, FLAT));
  shape([[63, 48], [77, 48], [77, 78], [63, 78]], 2, C.paper, FLAT);
  shape([[84, 48], [102, 47], [104, 62], [84, 63]], 2, C.yel, FLAT);
  [30, 90].forEach((x) => {
    dot(x, 80, 10.5);
    dot(x, 80, 4.2, C.paper);
  });
  ink([[1, 91], [56, 90], [115, 92]], 2.6);
}

/** The Hague: a parasol at Scheveningen, with the sea behind it. */
function parasol({ ink, shape, dot, palette: C }: Pen) {
  ink([[54, 78], [68, 74], [82, 79], [98, 75]], 2.6, { c: C.teal });
  ink([[66, 88], [80, 84], [98, 88]], 2.6, { c: C.teal });
  ink([[47, 18], [58, 98]], 3.6, { blunt: true, j: 0.4 });
  shape([[7, 52], [14, 29], [30, 14], [50, 11], [71, 18], [85, 38], [69, 37], [58, 42], [44, 40], [32, 46], [20, 44]], 3, C.coral, SNUG);
  shape([[32, 46], [34, 28], [45, 12], [54, 26], [58, 42], [44, 40]], 2.2, C.yel, SNUG);
  ink([[45, 12], [44, 4]], 3, { blunt: true, j: 0.2 });
  ink([[3, 99], [30, 95], [58, 98], [84, 95], [101, 99]], 3, { c: C.ochre });
  dot(24, 90, 6, C.ochre);
  ink(oval(24, 90, 6.4, 6.2, 8), 2, { closed: true, j: 0.4 });
}

/** Anywhere else: a poster pillar, the same one every town has. */
function pillar({ ink, shape, dot, blot, palette: C }: Pen) {
  shape([[12, 104], [13, 32], [51, 31], [52, 104]], 3, C.storm, FLAT);
  shape([[18, 39], [36, 37], [38, 64], [19, 66]], 2, C.yel, FLAT);
  shape([[34, 58], [48, 57], [49, 84], [35, 85]], 2, C.coral, FLAT);
  shape([[17, 72], [31, 71], [32, 94], [18, 95]], 2, C.teal, FLAT);
  blot([[24, 56], [24, 49], [29, 46], [32, 51], [29, 57]], PUPIL);
  shape([[5, 33], [10, 23], [21, 15], [32, 12], [43, 15], [54, 23], [59, 32], [32, 34]], 3, C.coral, SNUG);
  ink([[32, 12], [32, 6]], 3, { blunt: true, j: 0.2 });
  dot(32, 5, 3.2);
  shape([[7, 104], [57, 103], [58, 113], [6, 114]], 2.6, C.storm, FLAT);
}

/** Drawings that stand still: `at` picks the wobble. */
const still = (width: number, height: number, at: number, draw: (pen: Pen) => void): Vignette => ({
  width,
  height,
  rest: 0,
  draw: (pen) => {
    pen.seed = at;
    draw(pen);
  },
});

export const LANDMARKS = {
  dom: still(64, 120, 100000, dom),
  canalHouse: still(106, 114, 100200, canalHouse),
  erasmus: still(122, 96, 100400, erasmus),
  bus: still(116, 95, 100600, bus),
  parasol: still(104, 104, 100800, parasol),
  pillar: still(64, 117, 101000, pillar),
};

export type LandmarkName = keyof typeof LANDMARKS;

const BY_CITY = new Map<string, LandmarkName>([
  ['utrecht', 'dom'],
  ['amsterdam', 'canalHouse'],
  ['rotterdam', 'erasmus'],
  ['london', 'bus'],
  ['den-haag', 'parasol'],
  ['the-hague', 'parasol'],
]);

/** Purely decorative, so a city without a drawing of its own gets the poster pillar. */
export const landmarkFor = (citySlug: string): LandmarkName => BY_CITY.get(citySlug) ?? 'pillar';
