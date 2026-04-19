/**
 * Shared R2 S3 client + helpers used by the sync poster proxy, async
 * drafts/publish writer, and avatar uploader. Single `S3Client` singleton
 * so the AWS SDK is only booted once per process.
 */

import { NoSuchKey, S3Client } from "@aws-sdk/client-s3";

import { getSettings } from "../config/env";

let cached: S3Client | null = null;

export function getR2Client(): S3Client {
  if (cached !== null) return cached;
  const { accountId, accessKeyId, secretAccessKey } = getSettings().r2;
  if (!accountId) throw new Error("R2_ACCOUNT_ID is required for R2 client");
  if (!accessKeyId) throw new Error("R2_ACCESS_KEY_ID is required for R2 client");
  if (!secretAccessKey)
    throw new Error("R2_SECRET_ACCESS_KEY is required for R2 client");

  const endpoint =
    process.env.AWS_ENDPOINT_URL ?? `https://${accountId}.r2.cloudflarestorage.com`;
  cached = new S3Client({
    region: "auto",
    endpoint,
    credentials: { accessKeyId, secretAccessKey },
    forcePathStyle: true,
  });
  return cached;
}

export function resetR2ClientForTesting(): void {
  cached = null;
}

export function isNotFound(err: unknown): boolean {
  if (err instanceof NoSuchKey) return true;
  const e = err as { name?: string; $metadata?: { httpStatusCode?: number } };
  if (e?.$metadata?.httpStatusCode === 404) return true;
  if (e?.name === "NoSuchKey" || e?.name === "NotFound") return true;
  return false;
}

/**
 * Detect unsatisfiable byte-range errors. When a client requests a
 * range past EOF, S3/R2 surfaces this as `InvalidRange` with HTTP 416
 * (sometimes 400). The poster proxy translates the return value to a
 * structured 416 response instead of bubbling to a 500.
 */
export function isInvalidRange(err: unknown): boolean {
  const e = err as { name?: string; Code?: string; $metadata?: { httpStatusCode?: number } };
  if (e?.$metadata?.httpStatusCode === 416) return true;
  if (e?.name === "InvalidRange" || e?.Code === "InvalidRange") return true;
  return false;
}

export function coerceLastModified(value: Date | string | undefined): Date | null {
  if (!value) return null;
  if (value instanceof Date) return value;
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}
