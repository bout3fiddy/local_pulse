"""Nightly pg_dump to Cloudflare R2. Overwrites a single fixed key."""

import logging
import os
import subprocess
import sys
import tempfile

import boto3

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

BACKUP_KEY = "pg_backup/local_pulse_nightly.dump"


def main() -> None:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        logger.error("DATABASE_URL is not set")
        sys.exit(1)

    account_id = os.environ["R2_ACCOUNT_ID"]
    bucket = os.environ.get("R2_BACKUP_BUCKET", "localpulse-backup")

    with tempfile.NamedTemporaryFile(suffix=".dump", delete=True, delete_on_close=False) as tmp:
        logger.info("Starting pg_dump…")
        tmp.close()  # Release fd before pg_dump writes to the path.
        with open(tmp.name, "wb") as dump_file:
            proc = subprocess.run(
                [
                    "pg_dump",
                    f"--dbname={database_url}",
                    "--format=custom",
                    "--no-owner",
                    "--no-acl",
                ],
                stdout=dump_file,
                stderr=subprocess.PIPE,
            )
        if proc.returncode != 0:
            logger.error("pg_dump failed: %s", proc.stderr.decode())
            sys.exit(1)

        dump_size_mb = os.path.getsize(tmp.name) / (1024 * 1024)
        logger.info("pg_dump complete: %.1f MB", dump_size_mb)

        client = boto3.client(
            "s3",
            endpoint_url=f"https://{account_id}.eu.r2.cloudflarestorage.com",
            aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
            aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
            region_name="auto",
        )

        logger.info("Uploading to r2://%s/%s …", bucket, BACKUP_KEY)
        client.upload_file(
            tmp.name,
            bucket,
            BACKUP_KEY,
            ExtraArgs={"ContentType": "application/octet-stream"},
        )
    logger.info("Backup uploaded successfully.")


if __name__ == "__main__":
    main()
