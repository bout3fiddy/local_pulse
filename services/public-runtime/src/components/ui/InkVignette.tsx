import { clamp } from '@/lib/ink/math';
import { useInk } from '@/lib/ink/useInk';
import { VIGNETTES, type VignetteName } from '@/lib/ink/vignettes';

interface InkVignetteProps {
  name: VignetteName;
  /** For the ink bands, which stay dark in both themes. */
  onBand?: boolean;
  /** Hold still, for drawings beside something that has to be read. */
  still?: boolean;
  class?: string;
}

/** A small decorative drawing. Give it a width in CSS; the height follows from the sheet. */
export default function InkVignette(props: InkVignetteProps) {
  let canvas!: HTMLCanvasElement;
  const sheet = VIGNETTES[props.name];
  useInk(
    () => canvas,
    (pen, width, _height, t) => {
      const scale = width / sheet.width;
      // Pen weight that stays legible when the drawing shrinks.
      pen.heft = clamp(0.92 / scale, 0.95, 1.3);
      pen.at(0, 0, () => sheet.draw(pen, t), 0, scale);
    },
    { rest: sheet.rest, onBand: props.onBand, still: props.still, bite: 0.6 },
  );
  return (
    <canvas
      ref={canvas}
      class={`ink-vignette ${props.class ?? ''}`}
      style={{ 'aspect-ratio': `${sheet.width} / ${sheet.height}`, 'max-width': `${sheet.width}px` }}
      aria-hidden="true"
    />
  );
}
