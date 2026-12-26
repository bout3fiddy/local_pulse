/** Rules, tab strokes, frame edges and small icons as SVG masks, drawn with the same pen as the canvas artwork. */
import { INK_PALETTES } from '../src/lib/ink/palette';
import { lerp, wob } from '../src/lib/ink/math';
import { createPen, oval, type Pen, type Point, type Stroke } from '../src/lib/ink/pen';

/** Runs `draw` with a pen whose filled outlines end up in an SVG instead of on a canvas. */
function toSvg(width: number, height: number, draw: (pen: Pen) => void): string {
  let path = '';
  const point = (command: string) => (x: number, y: number) => {
    path += `${command}${Number(x.toFixed(1))} ${Number(y.toFixed(2))}`;
  };
  const recorder = {
    beginPath() {},
    moveTo: point('M'),
    lineTo: point('L'),
    closePath: () => (path += 'Z'),
    fill() {},
  };
  draw(createPen(recorder as unknown as CanvasRenderingContext2D, INK_PALETTES.dark));
  // Stretches to its mask box: rules never shrink below their drawn length, strokes may.
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}" preserveAspectRatio="none"><path d="${path}"/></svg>\n`;
}

const flatLine = (from: number, to: number, y: number, seed: number): Stroke => {
  const steps = Math.round((to - from) / 14);
  return Array.from({ length: steps + 1 }, (_, i): Point => {
    const x = lerp(from, to, i / steps);
    return [x, y + wob(seed, x / 78) * 1.1];
  });
};

const LINE = { raw: true, j: 0.9 };
/** Frame edges run off both ends, so they cross at the corners without thinning out. */
const EDGE = { raw: true, j: 0.6, blunt: true };

type IconLine = (points: Stroke, width: number, options?: { closed?: boolean; poly?: boolean; blunt?: boolean }) => void;

/** An icon thought out on a 24 x 24 grid, and inked four times as large so its curves stay round. */
function toIcon(draw: (line: IconLine) => void, seed: number): string {
  return toSvg(96, 96, (pen) => {
    pen.seed = seed;
    draw((points, width, options) => {
      const enlarged = points.map(([x, y]): Point => [x * 4, y * 4]);
      pen.ink(enlarged, width * 4, { j: 1.5, ...options });
    });
  });
}

/** File name (under assets/ink) to SVG source. */
export function inkStrokes(): Record<string, string> {
  return {
    'rule.svg': toSvg(1200, 8, (pen) => {
      pen.seed = 90200;
      pen.ink(flatLine(1, 1199, 4, 951), 2.3, LINE);
    }),
    // Quiet all the way along, until just before the right-hand end.
    'rule-pulse.svg': toSvg(1200, 44, (pen) => {
      const x = 1128;
      const y = 32;
      pen.seed = 90240;
      pen.ink(flatLine(1, x - 30, y, 961), 2.3, LINE);
      pen.ink(
        [[x - 33, y], [x - 25, y - 5], [x - 17, y + 1], [x - 5, y - 27], [x + 7, y + 8], [x + 15, y - 10], [x + 23, y], [x + 30, y]],
        2.3,
        { poly: true, j: 0.7 },
      );
      pen.ink(flatLine(x + 27, 1199, y, 962), 2.3, LINE);
    }),
    // One quick stroke under the current tab.
    'stroke.svg': toSvg(100, 8, (pen) => {
      pen.seed = 90280;
      pen.ink([[1, 4.6], [30, 3.2], [66, 4.4], [99, 3]], 3.2, { j: 0.6 });
    }),
    // The sides of a hand-drawn frame (`.ink-box`): one lying down, one standing up.
    'edge-across.svg': toSvg(1200, 6, (pen) => {
      pen.seed = 90320;
      pen.ink(flatLine(0, 1200, 3, 971), 1.9, EDGE);
    }),
    'edge-down.svg': toSvg(6, 1200, (pen) => {
      pen.seed = 90340;
      pen.ink(flatLine(0, 1200, 3, 981).map(([x, y]): Point => [y, x]), 1.9, EDGE);
    }),
    // Icons take the colour of the text beside them (InkIcon.tsx).
    'chevron.svg': toIcon((line) => {
      line([[2.8, 8.6], [7.4, 12.2], [11.8, 16.2], [16.4, 12], [21.4, 8]], 2.5);
    }, 90400),
    'check.svg': toIcon((line) => {
      line([[3.6, 12.4], [6.6, 15], [9.2, 19.4], [13.4, 11.8], [21, 4]], 3.6);
    }, 90420),
    'sun.svg': toIcon((line) => {
      line(oval(12, 12, 4.7, 4.5, 9), 2, { closed: true });
      for (let i = 0; i < 8; i++) {
        const a = (i / 8) * Math.PI * 2 + 0.1;
        const ray = (r: number, turn: number): Point => [12 + Math.cos(a + turn) * r, 12 + Math.sin(a + turn) * r];
        line([ray(7.6, 0), ray(9.2, 0.06), ray(i % 2 ? 10.6 : 11.5, 0.04)], 2);
      }
    }, 90440),
    'moon.svg': toIcon((line) => {
      line(
        [[14, 3], [7.4, 4.6], [3.6, 10], [4.6, 16.6], [10, 20.6], [16.4, 19.6], [20.8, 14.8], [15.6, 14.8], [11.8, 11.4], [11.6, 6.8]],
        2,
        { closed: true },
      );
    }, 90480),
    // A stub with a bite out of either side, a perforation and two lines of scribble.
    'ticket.svg': toIcon((line) => {
      line(
        [[1.8, 6], [12, 5.4], [22.2, 5.8], [22.3, 9.4], [20, 12], [22.2, 14.8], [22, 18.6], [12, 18.8], [2, 18.4], [1.8, 14.8], [4, 12.2], [1.9, 9.4]],
        1.9,
        { closed: true, poly: true },
      );
      [8, 11.2, 14.4].forEach((y) => line([[15.6, y], [15.4, y + 1.9]], 1.6, { blunt: true }));
      line([[6.8, 10.4], [9.4, 9.9], [12.2, 10.4]], 1.6);
      line([[6.8, 14], [8.8, 14.3], [10.8, 13.8]], 1.6);
    }, 90520),
  };
}
