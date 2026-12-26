import { hash } from './math';

/** Edge of the repeating paper tile, in pixels. */
export const PAPER_TILE = 220;

/** Alpha (0-255) of the paper's tooth at tile pixel `i`: tiny specks where the pencil skips. */
export function toothAlpha(i: number): number {
  const fine = hash(i * 31 + 7);
  const coarse = hash(Math.floor((i % PAPER_TILE) / 2) * 911 + Math.floor(i / PAPER_TILE / 2) * 3571);
  if (fine > 0.95) return 84;
  if (coarse > 0.88) return 40;
  return fine > 0.6 ? 12 : 0;
}

let tile: HTMLCanvasElement | undefined;

function toothTile(): HTMLCanvasElement {
  if (tile) return tile;
  const el = document.createElement('canvas');
  el.width = el.height = PAPER_TILE;
  const g = el.getContext('2d');
  if (g) {
    const image = g.createImageData(PAPER_TILE, PAPER_TILE);
    for (let i = 0; i < PAPER_TILE * PAPER_TILE; i++) image.data[i * 4 + 3] = toothAlpha(i);
    g.putImageData(image, 0, 0);
  }
  tile = el;
  return el;
}

/** Bite the paper's tooth out of everything drawn so far. */
export function biteTooth(g: CanvasRenderingContext2D, offset = 0, strength = 1): void {
  const tooth = g.createPattern(toothTile(), 'repeat');
  if (!tooth) return;
  g.save();
  g.setTransform(1, 0, 0, 1, -offset, -offset);
  g.globalAlpha = strength;
  g.globalCompositeOperation = 'destination-out';
  g.fillStyle = tooth;
  g.fillRect(0, 0, g.canvas.width + offset, g.canvas.height + offset);
  g.restore();
}
