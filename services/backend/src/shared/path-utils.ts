/**
 * Path security utilities. Port of `shared/path_utils.py`.
 * Normalize storage keys to prevent path-traversal attacks (CWE-22).
 */

import { posix } from "node:path";

export class StorageKeyError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "StorageKeyError";
  }
}

/**
 * Normalize and validate a storage key to prevent path traversal.
 * Throws StorageKeyError for malformed input.
 */
export function normalizeStorageKey(destinationKey: string): string {
  if (!destinationKey || typeof destinationKey !== "string") {
    throw new StorageKeyError(
      "Invalid destination key: must be a non-empty string",
    );
  }

  let decoded: string;
  try {
    decoded = decodeURIComponent(destinationKey);
  } catch {
    throw new StorageKeyError(
      "Invalid destination key: malformed URI encoding",
    );
  }

  if (decoded.includes("\x00")) {
    throw new StorageKeyError("Invalid destination key: null byte detected");
  }

  if (
    decoded.startsWith("/") ||
    decoded.startsWith("\\") ||
    decoded.includes("..")
  ) {
    throw new StorageKeyError(
      "Invalid destination key: path traversal detected",
    );
  }

  const normalized = posix
    .normalize(decoded.replace(/\\/g, "/"))
    .replace(/^\/+/, "");

  if (normalized.includes("..")) {
    throw new StorageKeyError(
      "Invalid destination key: path traversal detected",
    );
  }

  if (normalized === "" || normalized === ".") {
    throw new StorageKeyError(
      "Invalid destination key: path traversal detected",
    );
  }

  return normalized;
}
