"""One-time backfill: generate WebP derivatives for all existing posters on R2.

Fetches poster file_paths from the production database, downloads originals
from the public R2 URL, generates WebP derivatives, and uploads via S3 API.

Usage:
    DATABASE_URL=... uv run python platform/infra/scripts/backfill_webp_derivatives.py [--dry-run]

Set DATABASE_URL to the Postgres public URL (or pass via env).
R2 credentials come from .env / settings.
"""

import asyncio
import io
import logging
import os
import sys
from pathlib import Path
from urllib.parse import urljoin

import httpx
from PIL import Image, ImageOps

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

DERIVATIVE_WIDTHS = (320, 480, 640)
DERIVATIVE_WEBP_QUALITY = 60
DERIVATIVE_DIRNAME = "derivatives"
R2_PUBLIC_BASE = "https://pub-4d9c6122182048829bce73eacc0b75d1.r2.dev"


def _get_s3_client():
    from local_pulse.shared.settings import settings

    import boto3

    endpoint = os.environ.get("AWS_ENDPOINT_URL") or (
        f"https://{settings.r2_account_id}.r2.cloudflarestorage.com"
    )
    return (
        boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=settings.r2_access_key_id,
            aws_secret_access_key=settings.r2_secret_access_key,
            region_name="auto",
        ),
        settings.r2_bucket_name,
    )


def _webp_derivative_key(file_path: str, width: int) -> str:
    p = Path(file_path)
    webp_name = p.stem + ".webp"
    return str(p.parent / DERIVATIVE_DIRNAME / str(width) / webp_name)


def _generate_webp(image: Image.Image, width: int) -> bytes:
    scale = min(width / image.width, 1.0)
    w = max(int(image.width * scale), 1)
    h = max(int(image.height * scale), 1)
    resized = image.resize((w, h), Image.Resampling.LANCZOS)
    if resized.mode not in ("RGB", "RGBA", "L"):
        resized = resized.convert("RGBA" if resized.mode in ("PA", "LA") else "RGB")
    buf = io.BytesIO()
    resized.save(buf, format="WEBP", quality=DERIVATIVE_WEBP_QUALITY, method=4)
    return buf.getvalue()


async def main():
    dry_run = "--dry-run" in sys.argv
    force = "--force" in sys.argv

    db_url = os.environ.get("DATABASE_URL", "")
    if not db_url:
        raise SystemExit("DATABASE_URL not set")

    import asyncpg

    conn = await asyncpg.connect(db_url)
    rows = await conn.fetch(
        "SELECT file_path FROM posters WHERE file_path IS NOT NULL AND file_path != '' AND published = true"
    )
    await conn.close()
    logger.info("Found %d published posters", len(rows))

    s3_client, bucket = _get_s3_client()

    uploaded = 0
    skipped = 0
    errors = 0

    async with httpx.AsyncClient(timeout=30.0) as http:
        for i, row in enumerate(rows, 1):
            file_path = row["file_path"]
            # file_path may be a full URL or a relative path like "accepted/..."
            if file_path.startswith("http"):
                # Only allow URLs from the expected R2 public domain
                if not file_path.startswith(R2_PUBLIC_BASE):
                    logger.warning("  skipping non-R2 URL: %s", file_path[:120])
                    errors += 1
                    continue
                public_url = file_path
                # Extract the key from the URL
                object_key = file_path.split(".r2.dev/", 1)[-1] if ".r2.dev/" in file_path else file_path
            else:
                object_key = file_path
                public_url = f"{R2_PUBLIC_BASE}/{file_path}"

            logger.info("[%d/%d] %s", i, len(rows), object_key)

            # Check if WebP derivatives already exist for all widths
            if not force:
                all_exist = True
                for w in DERIVATIVE_WIDTHS:
                    dk = _webp_derivative_key(object_key, w)
                    try:
                        s3_client.head_object(Bucket=bucket, Key=dk)
                    except Exception:
                        all_exist = False
                        break

                if all_exist:
                    logger.info("  all derivatives exist, skipping")
                    skipped += len(DERIVATIVE_WIDTHS)
                    continue

            if dry_run:
                for w in DERIVATIVE_WIDTHS:
                    dk = _webp_derivative_key(object_key, w)
                    logger.info("  would create: %s", dk)
                continue

            try:
                resp = await http.get(public_url)
                if resp.status_code != 200:
                    logger.warning("  download failed: HTTP %d", resp.status_code)
                    errors += 1
                    continue

                with Image.open(io.BytesIO(resp.content)) as raw_image:
                    image = ImageOps.exif_transpose(raw_image)

                    for w in DERIVATIVE_WIDTHS:
                        dk = _webp_derivative_key(object_key, w)
                        if not force:
                            try:
                                s3_client.head_object(Bucket=bucket, Key=dk)
                                skipped += 1
                                continue
                            except Exception:
                                pass

                        webp_bytes = _generate_webp(image, w)
                        s3_client.put_object(
                            Bucket=bucket,
                            Key=dk,
                            Body=webp_bytes,
                            ContentType="image/webp",
                            CacheControl="public, max-age=31536000, immutable",
                        )
                        uploaded += 1
                        logger.info("  uploaded: %s (%d bytes)", dk, len(webp_bytes))

            except Exception:
                logger.exception("  FAILED: %s", object_key)
                errors += 1

    logger.info(
        "Done. uploaded=%d skipped=%d errors=%d (dry_run=%s)",
        uploaded, skipped, errors, dry_run,
    )


if __name__ == "__main__":
    asyncio.run(main())
