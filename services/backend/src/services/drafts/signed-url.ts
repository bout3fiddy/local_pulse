/**
 * Presigned GET URL builder for the private drafts bucket.
 *
 * Port of `DraftService._build_signed_media_url` in
 * `src/local_pulse/public_runtime/api/draft_routes.py`.
 *
 * The drafts bucket is private — the UI fetches preview + full-res
 * images through short-lived presigned URLs rather than the CDN. TTL
 * defaults to `DRAFT_SIGNED_URL_TTL_SECONDS` (15 minutes), mirroring the
 * Python `shared/status_constants.py` constant.
 */

import type { AsyncStorageClient } from "../../storage/async";
import { DRAFT_SIGNED_URL_TTL_SECONDS } from "../../shared/status-constants";

export interface DraftMediaSignedUrlDeps {
  readonly storage: AsyncStorageClient;
  readonly bucket: string;
  /** Override the default TTL (tests). */
  readonly ttlSeconds?: number;
}

/**
 * Return a presigned GET URL for `path`, or null when `path` is absent.
 * Errors propagate — callers above map them to 500 with a safe message.
 */
export async function buildSignedDraftMediaUrl(
  deps: DraftMediaSignedUrlDeps,
  path: string | null | undefined,
): Promise<string | null> {
  if (!path) return null;
  const ttl = deps.ttlSeconds ?? DRAFT_SIGNED_URL_TTL_SECONDS;
  const presigned = await deps.storage.presignGet(deps.bucket, path, ttl);
  return presigned.url;
}

export interface SignedMediaUrlPair {
  readonly mediaUrl: string | null;
  readonly previewUrl: string | null;
}

/**
 * Return `(media_url, preview_url)` for a media row.
 *
 * Python fallback semantics: when `preview_path` is absent and
 * `media_type` is image, we return the full-res URL as the "preview"
 * so the dashboard can still render via `<img>`. Video rows with no
 * preview get `preview_url = null` — the dashboard renders a video
 * placeholder rather than attempting to decode an MP4 into an image.
 */
export async function buildSignedMediaUrlPair(
  deps: DraftMediaSignedUrlDeps,
  args: {
    readonly storagePath: string | null | undefined;
    readonly previewPath: string | null | undefined;
    readonly mediaType: string | null | undefined;
  },
): Promise<SignedMediaUrlPair> {
  const [mediaUrl, presignedPreview] = await Promise.all([
    buildSignedDraftMediaUrl(deps, args.storagePath),
    buildSignedDraftMediaUrl(deps, args.previewPath),
  ]);
  const previewUrl =
    presignedPreview ??
    (args.mediaType === "image" || args.mediaType == null ? mediaUrl : null);
  return { mediaUrl, previewUrl };
}
