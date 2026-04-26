/**
 * Sentence detection backed by `Intl.Segmenter` (built-in ICU
 * segmentation, locale-aware, zero deps). Used by the input schema
 * (`event-input.ts`) and by the audit to enforce the three-slot
 * description shape.
 *
 * Why ICU over a regex: handles decimals (`19.30 EUR`) and ellipses
 * inside a sentence without inflating the count.
 */

const SEGMENTER = new Intl.Segmenter("en", { granularity: "sentence" });

/**
 * Count sentences in `text` using ICU sentence segmentation.
 *
 * Empty / whitespace-only input returns `0`. Each non-empty segment
 * counts as one sentence. Trailing whitespace and stray punctuation
 * inside a segment do not inflate the count.
 */
export function sentenceCount(text: string): number {
  const trimmed = text.trim();
  if (!trimmed) return 0;
  let count = 0;
  for (const segment of SEGMENTER.segment(trimmed)) {
    if (segment.segment.trim().length > 0) count += 1;
  }
  return count;
}
