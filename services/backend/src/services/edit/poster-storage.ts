/**
 * Poster media object-storage adapters. Port of the storage-side helpers
 * from `edit_routes.py` (`_cleanup_poster_storage`,
 * `_cleanup_uploaded_media_object`, `_store_uploaded_media_object`).
 *
 * Implementation strategy:
 *   - We keep the upload + delete side effects behind a narrow `PosterStorage`
 *     interface so callers (route handlers, tests) can inject an in-memory
 *     fake.
 *   - WP-07 (sync R2) and WP-10 (async R2) own the concrete implementations;
 *     this file only exports the interface + a thin default that delegates
 *     to `storage/async.ts` when a client is available. If neither side is
 *     wired yet, the default throws so the route layer fails loudly.
 *
 * STUB NOTE (deferred to WP-07/10):
 *   - `defaultPosterStorage()` returns a placeholder whose methods throw
 *     with a descriptive message. Once WP-07 provides the concrete sync
 *     client and WP-10 provides the async client, the route layer can
 *     pass a real instance via `registerEditRoutes({ storage: ... })`.
 */

import type { AsyncStorageClient } from "../../storage/async";

export interface StoredMediaObject {
  /** Object path written (`posters/{poster_id}/{uuid}.ext`). */
  readonly objectPath: string;
  /** Content-Type recorded on the object. */
  readonly contentType: string;
}

export interface UploadMediaObjectArgs {
  readonly posterId: string;
  readonly mediaType: "image" | "video";
  readonly filename: string;
  readonly contentType: string | null;
  readonly bytes: Uint8Array;
}

export interface PosterStorage {
  /** Persist an uploaded file, returning the object path. */
  uploadObject(args: UploadMediaObjectArgs): Promise<StoredMediaObject>;
  /** Delete a media object. Best-effort: return `false` on 404/failure. */
  deleteObject(objectPath: string): Promise<boolean>;
}

class UnconfiguredPosterStorage implements PosterStorage {
  async uploadObject(): Promise<StoredMediaObject> {
    throw new Error(
      "poster-storage not wired: WP-07/10 must register a concrete implementation",
    );
  }
  async deleteObject(): Promise<boolean> {
    return false;
  }
}

/**
 * Adapter that forwards to the shared async R2 client. The bucket name is
 * read from settings; caller injects the client so tests can stub.
 */
export function asyncClientPosterStorage(args: {
  readonly client: AsyncStorageClient;
  readonly bucketName: string;
  readonly pathPrefix?: string;
}): PosterStorage {
  const prefix = args.pathPrefix ?? "posters";
  return {
    async uploadObject(input) {
      const objectPath = `${prefix}/${input.posterId}/${randomHex(12)}${guessSuffix(input.filename)}`;
      const contentType = input.contentType ?? "application/octet-stream";
      await args.client.putObject(args.bucketName, objectPath, input.bytes, contentType);
      return { objectPath, contentType };
    },
    async deleteObject(objectPath) {
      try {
        await args.client.deleteObject(args.bucketName, objectPath);
        return true;
      } catch {
        return false;
      }
    },
  };
}

export function defaultPosterStorage(): PosterStorage {
  return new UnconfiguredPosterStorage();
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function randomHex(n: number): string {
  // A small, dependency-free hex generator — 12 bytes is enough for
  // object-key uniqueness in the poster bucket.
  const bytes = new Uint8Array(n);
  crypto.getRandomValues(bytes);
  return Array.from(bytes)
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

function guessSuffix(filename: string): string {
  const dot = filename.lastIndexOf(".");
  if (dot < 0) return "";
  return filename.slice(dot).toLowerCase();
}

// ---------------------------------------------------------------------------
// Cleanup helpers (pure) — used by DELETE /api/poster/{id}
// ---------------------------------------------------------------------------

export interface CleanupStatusArgs {
  readonly attempted: boolean;
  readonly errors: readonly string[];
}

export function computeCleanupStatus(
  args: CleanupStatusArgs,
): "success" | "failed" | "not_required" {
  if (args.attempted) return args.errors.length > 0 ? "failed" : "success";
  return args.errors.length > 0 ? "failed" : "not_required";
}

export interface CleanupInputs {
  readonly storage: PosterStorage;
  readonly filePath: string | null;
  readonly mediaObjectPaths: readonly string[];
}

/**
 * Delete the poster file + all related media objects. Returns the list of
 * error tags (empty iff all deletions succeeded). Errors are captured;
 * this helper never throws.
 */
export async function cleanupPosterStorage(
  inputs: CleanupInputs,
): Promise<string[]> {
  const errors: string[] = [];
  if (inputs.filePath) {
    const ok = await inputs.storage.deleteObject(inputs.filePath);
    if (!ok) errors.push("poster_file_delete_failed");
  }
  for (const p of inputs.mediaObjectPaths) {
    if (!p) continue;
    const ok = await inputs.storage.deleteObject(p);
    if (!ok) errors.push("poster_media_storage_delete_failed");
  }
  return errors;
}
