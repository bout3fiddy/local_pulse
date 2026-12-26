import { createEffect, onCleanup, onMount } from 'solid-js';
import { lerp, wob } from '@/lib/ink/math';
import { INK_PALETTES } from '@/lib/ink/palette';
import type { Pen, Point, Stroke } from '@/lib/ink/pen';
import { sketch } from '@/lib/ink/sketch';
import { theme } from '@/lib/theme';

/** Room around the table for overshooting lines and the pulse. Mirrors `.catalog-active-ink`. */
const BLEED_X = 8;
const BLEED_TOP = 44;

function rule(pen: Pen, from: number, to: number, y: number, weight: number, seed: number, alpha: number) {
  const line = Array.from({ length: 13 }, (_, i): Point => [lerp(from, to, i / 12), y + wob(seed, i * 0.8) * 1.1]);
  pen.ink(line, weight, { j: 0.7, a: alpha });
}

/** The Today column as one stroke of the same yellow as the cellar light. */
function todayColumn(left: number, width: number, top: number, bottom: number): Stroke {
  const edge = (seed: number, v: number) => wob(seed, v / 38) * 1.9 + wob(seed + 7, v / 11) * 0.7;
  const outline: Stroke = [];
  for (let x = 0; x <= width; x += 8) outline.push([left + x, top + 2 + edge(941, x)]);
  for (let y = top + 4; y < bottom; y += 8) outline.push([left + width + edge(942, y), y]);
  for (let x = width; x >= 0; x -= 8) outline.push([left + x, bottom + 3 + edge(943, x) * 1.4]);
  for (let y = bottom; y > top + 4; y -= 8) outline.push([left + edge(944, y), y]);
  return outline;
}

/** The top rule is the pulse again: quiet all the way along, until today. */
function pulseRule(pen: Pen, width: number, todayLeft: number, todayWidth: number) {
  const x0 = BLEED_X;
  const y0 = BLEED_TOP;
  const middle = todayLeft + todayWidth / 2;
  const k = Math.min(1, todayWidth / 110);
  const end = todayLeft + todayWidth;
  pen.seed = 90020;
  pen.ink([[x0, y0], [x0 + width * 0.25, y0 + 1], [todayLeft - 30, y0 - 0.5]], 2.4, { j: 1 });
  pen.ink(
    [
      [todayLeft - 32, y0], [middle - 34 * k, y0], [middle - 25 * k, y0 - 6], [middle - 17 * k, y0 + 1],
      [middle - 5 * k, y0 - 33 * k], [middle + 7 * k, y0 + 9], [middle + 15 * k, y0 - 11], [middle + 23 * k, y0], [end, y0],
    ],
    2.4,
    { poly: true, j: 0.8 },
  );
  pen.ink([[end - 3, y0], [x0 + width, y0 + 0.6]], 2.4, { j: 0.8 });
}

/**
 * Rules and Today column of the active-cities table, drawn with the same pen as the canal.
 * Must be the first child of `.catalog-active-table`: until it carries `data-inked` the table
 * keeps its plain CSS rules and yellow column.
 */
export default function ActiveCitiesInk() {
  let canvas!: HTMLCanvasElement;

  onMount(() => {
    const table = canvas.parentElement;
    if (!table || !('ResizeObserver' in window)) return;

    const draw = () => {
      const head = table.querySelector<HTMLElement>('.catalog-active-head');
      const today = head?.querySelector<HTMLElement>('.catalog-active-col-today');
      if (!head || !today) return;
      const rows = table.querySelectorAll<HTMLElement>('.catalog-active-row');
      // Crisp numbers sit on this, so the paper bites less than in the hero.
      const inked = sketch(canvas, { palette: INK_PALETTES[theme()], bite: 0.55 }, (pen) => {
        const right = BLEED_X + table.clientWidth;
        const todayLeft = BLEED_X + today.offsetLeft;
        rows.forEach((row, i) => {
          pen.seed = 90100 + i * 7;
          rule(pen, BLEED_X, right, BLEED_TOP + row.offsetTop + row.offsetHeight, 1.3, 900 + i, 0.3);
        });
        pen.g.fillStyle = pen.palette.yel;
        pen.trace(todayColumn(todayLeft, today.offsetWidth, BLEED_TOP, BLEED_TOP + table.clientHeight));
        pen.g.fill();
        pulseRule(pen, table.clientWidth, todayLeft, today.offsetWidth);
        pen.seed = 90060;
        rule(pen, BLEED_X, right, BLEED_TOP + head.offsetHeight, 1.5, 930, 0.62);
      });
      canvas.toggleAttribute('data-inked', inked);
    };

    const observer = new ResizeObserver(draw);
    observer.observe(table);
    onCleanup(() => observer.disconnect());
    createEffect(draw);
  });

  return <canvas ref={canvas} class="catalog-active-ink" aria-hidden="true" />;
}
