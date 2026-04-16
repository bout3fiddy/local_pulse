"""Generate small WebP thumbnails for draft media images.

The drafts bucket is private, so thumbnails are served via presigned URLs
rather than the CDN. Shrinking the bytes per card request is the cheapest
way to make the /publish dashboard feel as fast as the public poster grid.
"""

import io
import logging
from dataclasses import dataclass

from PIL import Image

from local_pulse.shared.image_errors import ImageLoadError
from local_pulse.shared.image_loader import ImageLoader
from local_pulse.shared.image_transformer import ImageTransformer

logger = logging.getLogger(__name__)

DRAFT_PREVIEW_MAX_DIMENSION = 480
DRAFT_PREVIEW_WEBP_QUALITY = 75
DRAFT_PREVIEW_SUFFIX = ".webp"
DRAFT_PREVIEW_CONTENT_TYPE = "image/webp"

_PREVIEW_IMAGE_LOADER = ImageLoader()
_PREVIEW_IMAGE_TRANSFORMER = ImageTransformer(resize_max_dimension=DRAFT_PREVIEW_MAX_DIMENSION)


@dataclass(frozen=True)
class DraftPreview:
    content: bytes
    content_type: str = DRAFT_PREVIEW_CONTENT_TYPE
    suffix: str = DRAFT_PREVIEW_SUFFIX


def build_draft_image_preview(image_bytes: bytes) -> DraftPreview | None:
    """Return a WebP thumbnail for a draft image, or ``None`` on failure.

    Never raises — a missing preview should not block the upload; the serializer
    falls back to the full-size signed URL when no preview_path is present.
    """
    try:
        image = _PREVIEW_IMAGE_LOADER.load_bytes(image_bytes)
        prepared = _PREVIEW_IMAGE_TRANSFORMER.prepare_image(image)
        buffer = io.BytesIO()
        prepared.save(
            buffer,
            format="WEBP",
            quality=DRAFT_PREVIEW_WEBP_QUALITY,
            method=4,
        )
        return DraftPreview(content=buffer.getvalue())
    except (ImageLoadError, OSError, ValueError, Image.DecompressionBombError) as exc:
        logger.warning("Failed to build draft image preview: %s", exc)
        return None
