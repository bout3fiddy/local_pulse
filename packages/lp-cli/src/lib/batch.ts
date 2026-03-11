import { mkdir, readFile, writeFile } from "node:fs/promises";
import { basename, dirname, extname, isAbsolute, join } from "node:path";

import {
  CliApiError,
  type IngestUploadOptions,
  type UploadResult,
  uploadPoster,
} from "./upload-client";

type BatchManifestEntry = {
  file: string;
  url?: string[] | string;
  city?: string;
  venuePlaceId?: string;
  context?: string;
  ticketUrl?: string;
  title?: string;
  datetime?: string;
  venue?: string;
  venueCity?: string;
  extraMedia?: string[] | string;
  draftId?: string;
  primaryMediaType?: "image" | "video";
  primarySortOrder?: number;
};

type BatchResult = {
  file: string;
  ok: boolean;
  response?: UploadResult;
  error?: string;
};

export type BatchRunResult = {
  results: BatchResult[];
  batch_summary: {
    total: number;
    succeeded: number;
    failed: number;
    failed_manifest_path: string | null;
  };
  next: string[];
};

export async function runBatchIngest(args: {
  apiUrl: string;
  token: string;
  manifestPath: string;
  concurrency: number;
  dryRun?: boolean;
}): Promise<BatchRunResult> {
  const entries = await readBatchManifest(args.manifestPath);
  const normalizedEntries = entries.map((entry) => normalizeManifestEntry(entry, args.manifestPath));
  const results = await mapWithConcurrency(normalizedEntries, args.concurrency, async (entry) => {
    try {
      const response = await uploadPoster(args.apiUrl, args.token, {
        ...entry,
        dryRun: args.dryRun,
      });
      return {
        file: entry.file,
        ok: true,
        response,
      } satisfies BatchResult;
    } catch (error) {
      if (
        error instanceof CliApiError &&
        (error.httpStatus === 401 || error.httpStatus === 403)
      ) {
        throw error;
      }
      return {
        file: entry.file,
        ok: false,
        error: error instanceof Error ? error.message : String(error),
      } satisfies BatchResult;
    }
  });

  const failedEntries = results
    .map((result, index) => ({ result, entry: normalizedEntries[index] }))
    .filter(({ result }) => !result.ok);

  const failedManifestPath =
    failedEntries.length > 0 ? await writeFailedManifest(args.manifestPath, failedEntries.map(({ entry }) => entry)) : null;

  return {
    results,
    batch_summary: {
      total: results.length,
      succeeded: results.filter((result) => result.ok).length,
      failed: failedEntries.length,
      failed_manifest_path: failedManifestPath,
    },
    next:
      failedManifestPath != null
        ? [`lp ingest --batch ${failedManifestPath}`]
        : [],
  };
}

async function readBatchManifest(path: string): Promise<BatchManifestEntry[]> {
  const raw = await readFile(path, "utf8");
  return raw
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line, index) => {
      try {
        return JSON.parse(line) as BatchManifestEntry;
      } catch (error) {
        throw new Error(
          `Invalid JSONL entry at line ${index + 1}: ${error instanceof Error ? error.message : String(error)}`,
        );
      }
    });
}

function normalizeManifestEntry(entry: BatchManifestEntry, manifestPath: string): IngestUploadOptions {
  const manifestDirectory = dirname(manifestPath);
  return {
    file: resolveManifestPath(entry.file, manifestDirectory),
    urls: normalizeStringArray(entry.url),
    city: entry.city,
    venuePlaceId: entry.venuePlaceId,
    context: entry.context,
    ticketUrl: entry.ticketUrl,
    title: entry.title,
    datetime: entry.datetime,
    venue: entry.venue,
    venueCity: entry.venueCity,
    extraMedia: normalizeStringArray(entry.extraMedia)?.map((path) =>
      resolveManifestPath(path, manifestDirectory),
    ),
    draftId: entry.draftId,
    primaryMediaType: entry.primaryMediaType,
    primarySortOrder: entry.primarySortOrder,
  };
}

function resolveManifestPath(path: string, manifestDirectory: string): string {
  return isAbsolute(path) ? path : join(manifestDirectory, path);
}

function normalizeStringArray(value?: string[] | string): string[] | undefined {
  if (Array.isArray(value)) {
    return value;
  }
  if (typeof value === "string" && value.trim()) {
    return [value.trim()];
  }
  return undefined;
}

async function writeFailedManifest(
  manifestPath: string,
  failedEntries: IngestUploadOptions[],
): Promise<string> {
  const manifestBaseName = basename(manifestPath, extname(manifestPath));
  const path = join(dirname(manifestPath), `${manifestBaseName}-failed.jsonl`);
  await mkdir(dirname(path), { recursive: true });
  const payload = failedEntries
    .map((entry) =>
      JSON.stringify({
        file: entry.file,
        url: entry.urls,
        city: entry.city,
        venuePlaceId: entry.venuePlaceId,
        context: entry.context,
        ticketUrl: entry.ticketUrl,
        title: entry.title,
        datetime: entry.datetime,
        venue: entry.venue,
        venueCity: entry.venueCity,
        extraMedia: entry.extraMedia,
        draftId: entry.draftId,
        primaryMediaType: entry.primaryMediaType,
        primarySortOrder: entry.primarySortOrder,
      }),
    )
    .join("\n");
  await writeFile(path, payload + (payload ? "\n" : ""), "utf8");
  return path;
}

async function mapWithConcurrency<T, R>(
  items: T[],
  concurrency: number,
  mapper: (item: T, index: number) => Promise<R>,
): Promise<R[]> {
  const safeConcurrency = Math.max(1, Math.floor(concurrency));
  const results = new Array<R>(items.length);
  let cursor = 0;

  await Promise.all(
    Array.from({ length: Math.min(safeConcurrency, items.length) }, async () => {
      while (cursor < items.length) {
        const index = cursor;
        cursor += 1;
        results[index] = await mapper(items[index], index);
      }
    }),
  );

  return results;
}
