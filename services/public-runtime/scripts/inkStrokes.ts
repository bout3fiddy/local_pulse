/** Rules and tab strokes as SVG masks, drawn with the same pen as the canvas artwork. */
import { INK_PALETTES } from '../src/lib/ink/palette';
import { lerp, wob } from '../src/lib/ink/math';
import { createPen, type Pen, type Point, type Stroke } from '../src/lib/ink/pen';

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
  };
}
