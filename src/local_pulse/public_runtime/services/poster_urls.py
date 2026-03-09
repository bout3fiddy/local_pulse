import logging

from local_pulse.shared.published_storage import (
    build_published_poster_url,
    iter_allowed_public_storage_base_urls,
)
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)


def build_poster_url(file_path: str | None) -> str:
    """Build a public URL for a poster file path."""
    return build_published_poster_url(
        file_path,
        storage_dir=settings.poster_storage_dir,
        allowed_public_base_urls=iter_allowed_public_storage_base_urls(
            settings.r2_public_url,
            settings.poster_cdn_public_url,
        ),
        logger=logger,
    )
