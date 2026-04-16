/**
 * Translate a `CropData` rectangle into the inline CSS needed to frame an
 * image inside an `overflow: hidden` container such that only the crop region
 * is visible. The image is scaled up (via `width`/`height` > 100%) so the
 * crop rectangle fills the container, then offset with negative `left`/`top`.
 */

import type { CropData } from '@/components/UploadModal/types';

type CropCoverStyle = Record<string, string>;

const FULL_COVER_STYLE: CropCoverStyle = Object.freeze({
  width: '100%',
  height: '100%',
  'object-fit': 'cover',
});

/**
 * Build the style map that renders a crop region as the visible frame.
 *
 * When `crop` is absent the image should fall back to a plain cover-fit — the
 * poster container already has `overflow: hidden`, so no offset math needed.
 */
export function toCropCoverStyle(
  crop: CropData | null | undefined,
): CropCoverStyle {
  if (!crop) return FULL_COVER_STYLE;

  // Scale factors express "natural image size / crop window size" as a
  // percentage. The image then extends beyond the container; the negative
  // offsets slide it so the crop top-left lands at the container origin.
  const widthPct = (crop.naturalWidth / crop.width) * 100;
  const heightPct = (crop.naturalHeight / crop.height) * 100;
  const leftOffsetPct = (crop.x / crop.width) * 100;
  const topOffsetPct = (crop.y / crop.height) * 100;

  return {
    position: 'absolute',
    width: `${widthPct}%`,
    height: `${heightPct}%`,
    left: `${-leftOffsetPct}%`,
    top: `${-topOffsetPct}%`,
  };
}
