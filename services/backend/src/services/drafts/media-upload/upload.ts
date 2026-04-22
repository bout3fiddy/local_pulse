import type { AsyncStorageClient } from "../../../storage/async";
import { derivativeKeyFor } from "../media-preview";
import type { MediaArtifacts } from "./artifacts";

export interface UploadedArtifacts {
  readonly objectPath: string;
  readonly previewPath: string | null;
  readonly derivativePaths: readonly string[];
}

interface UploadArgs {
  readonly storage: AsyncStorageClient;
  readonly bucket: string;
  readonly internalUserId: string;
  readonly objectKey: string;
  readonly artifacts: MediaArtifacts;
}

/**
 * Write the primary object, the (optional) preview, and every
 * responsive derivative to R2. Primary failures are hard errors;
 * preview and derivative failures are best-effort (warn + continue)
 * so the row still inserts.
 *
 * The primary PUT happens inside the caller's try/catch so it can
 * return a 500 response before any DB mutation runs.
 */
export async function uploadMediaArtifacts(args: UploadArgs): Promise<UploadedArtifacts> {
  const objectPath = `${args.internalUserId}/${args.objectKey}${args.artifacts.uploadExt}`;
  await args.storage.putObject(
    args.bucket,
    objectPath,
    args.artifacts.uploadBytes,
    args.artifacts.uploadContentType,
  );

  const preview = args.artifacts.preview;
  let previewPath: string | null = null;
  if (preview) {
    const candidate = `${args.internalUserId}/${args.objectKey}_preview${preview.suffix}`;
    try {
      await args.storage.putObject(args.bucket, candidate, preview.content, preview.contentType);
      previewPath = candidate;
    } catch (err) {
      console.warn("[drafts] Failed to upload draft media preview:", err);
    }
  }

  const derivativePaths: string[] = [];
  if (args.artifacts.derivatives.length > 0) {
    const results = await Promise.allSettled(
      args.artifacts.derivatives.map((d) => {
        const key = derivativeKeyFor(args.internalUserId, args.objectKey, d.width);
        return args.storage
          .putObject(args.bucket, key, d.content, d.contentType)
          .then(() => key);
      }),
    );
    for (const r of results) {
      if (r.status === "fulfilled") {
        derivativePaths.push(r.value);
      } else {
        console.warn("[drafts] Failed to upload draft media derivative:", r.reason);
      }
    }
  }

  return { objectPath, previewPath, derivativePaths };
}

/**
 * Best-effort delete of the primary + preview + derivative objects
 * uploaded before a failing row-insert transaction. Never throws —
 * individual failures are logged and swallowed so the caller can still
 * return its typed error response.
 */
export async function cleanupOrphans(
  storage: AsyncStorageClient,
  bucket: string,
  uploaded: UploadedArtifacts,
): Promise<void> {
  const paths: string[] = [
    uploaded.objectPath,
    ...(uploaded.previewPath ? [uploaded.previewPath] : []),
    ...uploaded.derivativePaths,
  ];
  await Promise.all(
    paths.map((p) =>
      storage.deleteObject(bucket, p).catch((err: unknown) => {
        console.error(`[drafts] Failed to delete orphaned draft media ${p}:`, err);
      }),
    ),
  );
}
