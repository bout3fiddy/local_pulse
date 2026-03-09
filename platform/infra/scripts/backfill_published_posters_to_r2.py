#!/usr/bin/env python3
"""Backfill published poster/media objects from Supabase or a local export into R2."""

import argparse
import json
import mimetypes
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import boto3
import requests

from local_pulse.shared.path_utils import normalize_storage_key
from local_pulse.shared.published_storage import (
    build_public_storage_url,
    normalize_public_storage_base_url,
)
from local_pulse.shared.settings import settings

SUPABASE_LIST_LIMIT = 1000
DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_PREFIXES = ("accepted", "media")


@dataclass(frozen=True)
class SourceObject:
    key: str
    size: int | None
    etag: str | None
    content_type: str | None
    public_url: str | None = None
    local_path: str | None = None


@dataclass(frozen=True)
class ManifestRow:
    key: str
    prefix_group: str
    source_size: int | None
    source_etag: str | None
    destination_exists: bool
    destination_size: int | None
    destination_etag: str | None
    copy_result: str
    public_get_status: str | None = None


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Backfill published poster/media objects into the configured R2 bucket.",
    )
    parser.add_argument("--source-dir")
    parser.add_argument("--source-bucket", default="posters")
    parser.add_argument("--source-supabase-url", default=os.getenv("SUPABASE_URL"))
    parser.add_argument("--source-supabase-service-key", default=os.getenv("SUPABASE_SECRET_KEY"))
    parser.add_argument("--source-public-base-url")
    parser.add_argument("--destination-bucket", default=settings.r2_bucket_name)
    parser.add_argument("--destination-public-base-url", default=settings.r2_public_url)
    parser.add_argument("--r2-account-id", default=settings.r2_account_id)
    parser.add_argument("--r2-access-key-id", default=settings.r2_access_key_id)
    parser.add_argument("--r2-secret-access-key", default=settings.r2_secret_access_key)
    parser.add_argument("--aws-endpoint-url", default=os.getenv("AWS_ENDPOINT_URL"))
    parser.add_argument("--manifest-out")
    parser.add_argument("--sample", type=int)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--overwrite-mismatched", action="store_true")
    parser.add_argument("--verify-public-get-sample", type=int, default=0)
    parser.add_argument(
        "--prefix",
        action="append",
        dest="prefixes",
        default=[],
        help="Prefix to inventory. Repeat to override the default accepted/media prefixes.",
    )
    return parser


def _default_source_public_base_url(source_bucket: str, source_supabase_url: str | None) -> str | None:
    if not source_supabase_url:
        return None
    return f"{source_supabase_url.rstrip('/')}/storage/v1/object/public/{source_bucket}"


def _build_r2_client(args: argparse.Namespace) -> Any:
    endpoint_url = args.aws_endpoint_url
    if not endpoint_url:
        if not args.r2_account_id:
            raise ValueError("R2 account ID is required when AWS_ENDPOINT_URL is not set")
        endpoint_url = f"https://{args.r2_account_id}.r2.cloudflarestorage.com"
    if not args.r2_access_key_id:
        raise ValueError("R2 access key ID is required")
    if not args.r2_secret_access_key:
        raise ValueError("R2 secret access key is required")

    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=args.r2_access_key_id,
        aws_secret_access_key=args.r2_secret_access_key,
        region_name="auto",
    )


def _filesystem_source_objects(source_dir: str, prefixes: tuple[str, ...]) -> list[SourceObject]:
    root = Path(source_dir).resolve()
    objects: list[SourceObject] = []
    for prefix in prefixes:
        prefix_root = (root / prefix).resolve()
        if not prefix_root.exists():
            continue
        for path in sorted(p for p in prefix_root.rglob("*") if p.is_file()):
            key = normalize_storage_key(path.relative_to(root).as_posix())
            objects.append(
                SourceObject(
                    key=key,
                    size=path.stat().st_size,
                    etag=None,
                    content_type=mimetypes.guess_type(path.name)[0],
                    local_path=str(path),
                )
            )
    return objects


def _supabase_source_objects(
    *,
    source_bucket: str,
    source_supabase_url: str,
    source_supabase_service_key: str,
    source_public_base_url: str,
    prefixes: tuple[str, ...],
) -> list[SourceObject]:
    listed: dict[str, SourceObject] = {}
    for prefix in prefixes:
        for source_object in _list_supabase_prefix_recursive(
            source_bucket=source_bucket,
            source_supabase_url=source_supabase_url,
            source_supabase_service_key=source_supabase_service_key,
            source_public_base_url=source_public_base_url,
            prefix=prefix,
        ):
            listed[source_object.key] = source_object
    return [listed[key] for key in sorted(listed)]


def _list_supabase_prefix_recursive(
    *,
    source_bucket: str,
    source_supabase_url: str,
    source_supabase_service_key: str,
    source_public_base_url: str,
    prefix: str,
) -> list[SourceObject]:
    objects: list[SourceObject] = []
    offset = 0
    endpoint = f"{source_supabase_url.rstrip('/')}/storage/v1/object/list/{source_bucket}"
    headers = {
        "apikey": source_supabase_service_key,
        "Authorization": f"Bearer {source_supabase_service_key}",
        "Content-Type": "application/json",
    }

    while True:
        response = requests.post(
            endpoint,
            headers=headers,
            json={
                "prefix": prefix,
                "limit": SUPABASE_LIST_LIMIT,
                "offset": offset,
                "sortBy": {"column": "name", "order": "asc"},
            },
            timeout=DEFAULT_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, list):
            raise ValueError(f"unexpected Supabase list payload for prefix {prefix!r}: {payload!r}")

        for item in payload:
            name = str(item.get("name") or "").strip("/")
            if not name:
                continue
            object_key = normalize_storage_key("/".join(part for part in (prefix, name) if part))
            metadata = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
            size = _coerce_int(metadata.get("size"))
            etag = _normalize_etag(metadata.get("eTag") or metadata.get("etag"))
            content_type = metadata.get("mimetype")
            if size is None and not item.get("id"):
                objects.extend(
                    _list_supabase_prefix_recursive(
                        source_bucket=source_bucket,
                        source_supabase_url=source_supabase_url,
                        source_supabase_service_key=source_supabase_service_key,
                        source_public_base_url=source_public_base_url,
                        prefix=object_key,
                    )
                )
                continue

            objects.append(
                SourceObject(
                    key=object_key,
                    size=size,
                    etag=etag,
                    content_type=str(content_type) if content_type else None,
                    public_url=build_public_storage_url(source_public_base_url, object_key),
                )
            )

        if len(payload) < SUPABASE_LIST_LIMIT:
            break
        offset += SUPABASE_LIST_LIMIT

    return objects


def _coerce_int(value: object) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _normalize_etag(value: object) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    return value.strip('"')


def _destination_metadata(client: Any, bucket: str, key: str) -> tuple[bool, int | None, str | None]:
    try:
        response = client.head_object(Bucket=bucket, Key=key)
    except client.exceptions.ClientError as exc:
        error_code = exc.response.get("Error", {}).get("Code", "")
        if error_code in {"404", "NoSuchKey", "NotFound"}:
            return False, None, None
        raise
    return (
        True,
        _coerce_int(response.get("ContentLength")),
        _normalize_etag(response.get("ETag")),
    )


def _copy_source_object(client: Any, bucket: str, source_object: SourceObject) -> None:
    if source_object.local_path:
        with open(source_object.local_path, "rb") as source_file:
            client.put_object(
                Bucket=bucket,
                Key=source_object.key,
                Body=source_file,
                ContentType=source_object.content_type
                or mimetypes.guess_type(source_object.key)[0]
                or "application/octet-stream",
            )
        return

    if not source_object.public_url:
        raise ValueError(f"missing public URL for source object {source_object.key}")
    with requests.get(source_object.public_url, stream=True, timeout=DEFAULT_TIMEOUT_SECONDS) as response:
        response.raise_for_status()
        response.raw.decode_content = True
        client.upload_fileobj(
            response.raw,
            bucket,
            source_object.key,
            ExtraArgs={
                "ContentType": response.headers.get("Content-Type")
                or source_object.content_type
                or "application/octet-stream",
            },
        )


def _prefix_group(key: str) -> str:
    if key.startswith("accepted/derivatives/"):
        return "accepted/derivatives"
    return key.split("/", 1)[0]


def _summarize_manifest(rows: list[ManifestRow]) -> dict[str, dict[str, int]]:
    summary: dict[str, dict[str, int]] = {}
    for row in rows:
        prefix_summary = summary.setdefault(row.prefix_group, {})
        prefix_summary["total"] = prefix_summary.get("total", 0) + 1
        prefix_summary[row.copy_result] = prefix_summary.get(row.copy_result, 0) + 1
    return summary


def _write_manifest(manifest_out: str | None, rows: list[ManifestRow]) -> None:
    if not manifest_out:
        return
    output_path = Path(manifest_out)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(asdict(row), sort_keys=True))
            handle.write("\n")


def _verify_public_gets(
    *,
    destination_public_base_url: str | None,
    rows: list[ManifestRow],
    sample_size: int,
) -> dict[str, str]:
    if not destination_public_base_url or sample_size <= 0:
        return {}

    results: dict[str, str] = {}
    successful_rows = [row for row in rows if row.copy_result in {"already_present", "copied"}]
    for row in successful_rows[:sample_size]:
        public_url = build_public_storage_url(destination_public_base_url, row.key)
        response = requests.get(public_url, stream=True, timeout=DEFAULT_TIMEOUT_SECONDS)
        try:
            results[row.key] = str(response.status_code)
        finally:
            response.close()
    return results


def main() -> int:
    args = _parser().parse_args()
    prefixes = tuple(args.prefixes or DEFAULT_PREFIXES)
    destination_bucket = args.destination_bucket
    if not destination_bucket:
        raise ValueError("destination bucket is required")

    source_public_base_url = args.source_public_base_url or _default_source_public_base_url(
        args.source_bucket,
        args.source_supabase_url,
    )
    if source_public_base_url:
        source_public_base_url = normalize_public_storage_base_url(source_public_base_url)
    destination_public_base_url = (
        normalize_public_storage_base_url(args.destination_public_base_url)
        if args.destination_public_base_url
        else None
    )

    if args.source_dir:
        source_objects = _filesystem_source_objects(args.source_dir, prefixes)
    else:
        if not args.source_supabase_url:
            raise ValueError("source Supabase URL is required when --source-dir is not provided")
        if not args.source_supabase_service_key:
            raise ValueError(
                "source Supabase service key is required when --source-dir is not provided"
            )
        if not source_public_base_url:
            raise ValueError("source public base URL is required")
        source_objects = _supabase_source_objects(
            source_bucket=args.source_bucket,
            source_supabase_url=args.source_supabase_url,
            source_supabase_service_key=args.source_supabase_service_key,
            source_public_base_url=source_public_base_url,
            prefixes=prefixes,
        )

    if args.sample is not None:
        source_objects = source_objects[: args.sample]

    client = _build_r2_client(args)
    manifest_rows: list[ManifestRow] = []
    for source_object in source_objects:
        destination_exists, destination_size, destination_etag = _destination_metadata(
            client,
            destination_bucket,
            source_object.key,
        )
        copy_result = "already_present"
        size_matches = source_object.size is not None and source_object.size == destination_size
        etag_matches = source_object.etag is not None and source_object.etag == destination_etag
        if not destination_exists:
            copy_result = "dry_run_missing" if args.dry_run else "copied"
            if not args.dry_run:
                _copy_source_object(client, destination_bucket, source_object)
                destination_exists, destination_size, destination_etag = _destination_metadata(
                    client,
                    destination_bucket,
                    source_object.key,
                )
        elif source_object.size is not None and not size_matches and not etag_matches:
            if args.overwrite_mismatched and not args.dry_run:
                _copy_source_object(client, destination_bucket, source_object)
                destination_exists, destination_size, destination_etag = _destination_metadata(
                    client,
                    destination_bucket,
                    source_object.key,
                )
                copy_result = "overwritten_mismatch"
            else:
                copy_result = "destination_mismatch"

        manifest_rows.append(
            ManifestRow(
                key=source_object.key,
                prefix_group=_prefix_group(source_object.key),
                source_size=source_object.size,
                source_etag=source_object.etag,
                destination_exists=destination_exists,
                destination_size=destination_size,
                destination_etag=destination_etag,
                copy_result=copy_result,
            )
        )

    public_get_results = _verify_public_gets(
        destination_public_base_url=destination_public_base_url,
        rows=manifest_rows,
        sample_size=args.verify_public_get_sample,
    )
    if public_get_results:
        manifest_rows = [
            ManifestRow(
                **{
                    **asdict(row),
                    "public_get_status": public_get_results.get(row.key),
                }
            )
            for row in manifest_rows
        ]

    _write_manifest(args.manifest_out, manifest_rows)
    print(
        json.dumps(
            {
                "object_count": len(manifest_rows),
                "summary": _summarize_manifest(manifest_rows),
                "manifest_out": args.manifest_out,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
