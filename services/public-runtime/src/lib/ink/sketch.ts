import { biteTooth } from './paper';
import type { InkPalette } from './palette';
import { createPen, type Pen } from './pen';

interface SketchOptions {
  palette: InkPalette;
  boil?: number;
  /** How hard the paper bites, 0..1. */
  bite?: number;
}

export const pixelRatio = () => Math.min(window.devicePixelRatio || 1, 2);

/** Redraw a small in-page canvas at its CSS size. Returns false when there is nothing to draw on. */
export function sketch(
  canvas: HTMLCanvasElement,
  { palette, boil = 0, bite = 1 }: SketchOptions,
  draw: (pen: Pen, width: number, height: number) => void,
): boolean {
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  const g = width && height ? canvas.getContext('2d') : null;
  if (!g) return false;
  const ratio = pixelRatio();
  const pixelWidth = Math.round(width * ratio);
  const pixelHeight = Math.round(height * ratio);
  if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
    canvas.width = pixelWidth;
    canvas.height = pixelHeight;
  }
  g.setTransform(ratio, 0, 0, ratio, 0, 0);
  g.clearRect(0, 0, width, height);
  g.lineJoin = g.lineCap = 'round';
  const pen = createPen(g, palette);
  pen.boil = boil;
  draw(pen, width, height);
  biteTooth(g, 0, bite);
  return true;
}
