#!/usr/bin/env bun
/**
 * Local-only write CLI for Local Pulse (operator-only; gated by local Railway DB + R2 access).
 *
 * Usage (via Railway env):
 *   railway run -- bun run scripts/lp-write.ts publish <event.json> <poster-file>...
 *   railway run -- bun run scripts/lp-write.ts delete <poster_id>
 *   railway run -- bun run scripts/lp-write.ts purge
 *   bun run scripts/lp-write.ts schema
 *
 * Never exposed over HTTP. Refuses write operations without `DATABASE_PUBLIC_URL`
 * or `DATABASE_URL` in the environment.
 */

import { randomUUID } from "node:crypto";
import { readFile } from "node:fs/promises";
import { basename, extname } from "node:path";

import {
  EventDraftDataSchema,
  EventInputObjectSchema,
  eventInputJsonSchema,
  type EventDraftData,
} from "@localpulse/api-contracts";

import { EDGE_TAG_DATA } from "../src/config/constants";
import { getSettings } from "../src/config/env";
import { closePool, getPool } from "../src/db/pool";
import { deleteDraftInTransaction, insertDraft } from "../src/db/queries/drafts";
import { buildMediaArtifacts } from "../src/services/drafts/media-upload/artifacts";
import { insertMediaRowTx } from "../src/services/drafts/media-upload/insert";
import {
  cleanupOrphans,
  uploadMediaArtifacts,
  type UploadedArtifacts,
} from "../src/services/drafts/media-upload/upload";
import { validateMediaBytes } from "../src/services/drafts/media-upload/validate";
import { purgeEdgeTags } from "../src/services/edge-cache/purge";
import { publishDraft } from "../src/services/publish";
import { sha256Hex } from "../src/services/publish/hash";
import { isUuid } from "../src/shared/uuid";
import { createAsyncR2Client } from "../src/storage/async-s3";

const VIDEO_EXTS = new Set([".mp4", ".mov", ".m4v", ".webm"]);
const OPERATOR_EMAIL = process.env.LP_OPERATOR_EMAIL ?? "operator@localpulse.nl";
const OPERATOR_USER_ID = "00000000-0000-0000-0000-000000000001";

function printUsage(): void {
  process.stderr.write(`Usage:
  lp-write.ts publish <event.json> <poster-file>... [--json]
  lp-write.ts delete <poster_id> [--json]
  lp-write.ts purge
  lp-write.ts schema

Requires local Railway environment (DATABASE_PUBLIC_URL or DATABASE_URL + R2_*).
`);
}

export function requireDatabaseUrl(): void {
  const url = process.env.DATABASE_PUBLIC_URL ?? process.env.DATABASE_URL;
  if (!url || !url.trim()) {
    throw new Error(
      "Refusing to run without database access: set DATABASE_PUBLIC_URL or DATABASE_URL (e.g. via `railway run -- bun run lp:write ...`).",
    );
  }
  // `getPool()` reads DATABASE_URL, which under `railway run` is the private address
  // this machine cannot reach.
  process.env.DATABASE_URL = url;
}

export async function readEventJson(pathArg: string): Promise<EventDraftData> {
  const rawText =
    pathArg === "-"
      ? await new Response(Bun.stdin.stream()).text()
      : await readFile(pathArg, "utf8");
  const raw = JSON.parse(rawText) as Record<string, unknown>;

  // Accept either canonical EventDraftData (flat description) or structured
  // EventInputObjectSchema ({ description: { intro, lineup_focus, experience_focus } }).
  if (
    raw &&
    typeof raw === "object" &&
    raw.description &&
    typeof raw.description === "object" &&
    !Array.isArray(raw.description)
  ) {
    const parsedInput = EventInputObjectSchema.parse(raw);
    const { intro, lineup_focus, experience_focus } = parsedInput.description;
    // The event page shows `description` first, so the intro stays out of the paragraphs.
    const paragraphs = [lineup_focus, experience_focus]
      .map((s) => s.trim())
      .filter(Boolean);
    const flattened = {
      ...parsedInput,
      description: intro.trim(),
      description_paragraphs: paragraphs,
    };
    return EventDraftDataSchema.parse(flattened);
  }

  return EventDraftDataSchema.parse(raw);
}

/** Show the change on the site now instead of when the edge copy expires. */
async function purgeEventData(): Promise<boolean> {
  const outcome = await purgeEdgeTags([EDGE_TAG_DATA]);
  if (outcome.status === "purged") return true;
  const reason =
    outcome.status === "failed"
      ? outcome.reason
      : "CLOUDFLARE_ZONE_ID / CLOUDFLARE_PURGE_TOKEN are not set";
  process.stderr.write(
    `Edge cache not purged (${reason}). The site shows the old data until the edge copy expires; \`lp-write.ts purge\` retries.\n`,
  );
  return false;
}

async function runPublish(args: string[], jsonOutput: boolean): Promise<void> {
  if (args.length < 2) {
    throw new Error("Usage: lp-write.ts publish <event.json> <poster-file>...");
  }
  requireDatabaseUrl();

  const [eventPath, ...posterPaths] = args as [string, ...string[]];
  const eventData = await readEventJson(eventPath);
  const settings = getSettings();

  if (!settings.r2.bucketName || !settings.r2.accountId) {
    throw new Error(
      "Missing R2 credentials (R2_BUCKET_NAME / R2_ACCOUNT_ID / R2_ACCESS_KEY_ID / R2_SECRET_ACCESS_KEY). Run via `railway run`.",
    );
  }

  const sql = getPool();
  const storage = createAsyncR2Client();
  const draftsBucket = settings.media.draftsBucketName;
  const postersBucket = settings.r2.bucketName;

  const firstBytes = new Uint8Array(await readFile(posterPaths[0]!));
  const primarySha = sha256Hex(firstBytes);

  const draft = await insertDraft(sql, {
    userEmail: OPERATOR_EMAIL,
    urls: [],
    ticketUrl: eventData.ticketing_url ?? null,
    locationHint: eventData.venue_city ?? null,
    extraContext: null,
    status: "ready",
    errorMessage: null,
    metadata: { source: "lp-write" },
    eventData: eventData as unknown as Record<string, unknown>,
    primaryPosterSha256: primarySha,
  });
  if (!draft) throw new Error("Failed to insert transient draft row.");

  const uploadedForCleanup: UploadedArtifacts[] = [];
  try {
    for (let i = 0; i < posterPaths.length; i++) {
      const filePath = posterPaths[i]!;
      const bytes = i === 0 ? firstBytes : new Uint8Array(await readFile(filePath));
      const fileName = basename(filePath);
      const ext = extname(fileName).toLowerCase();
      const mediaType = VIDEO_EXTS.has(ext) ? "video" : "image";
      const file = new File([bytes], fileName);

      const validated = await validateMediaBytes({
        file,
        bytes,
        mediaType,
        maxVideoUploadBytes: settings.media.maxVideoUploadBytes,
      });
      const artifacts = await buildMediaArtifacts({
        bytes: validated.bytes,
        ext: validated.ext,
        mediaType,
        file,
        settings: settings.media,
      });
      const uploaded = await uploadMediaArtifacts({
        storage,
        bucket: draftsBucket,
        internalUserId: OPERATOR_USER_ID,
        objectKey: randomUUID(),
        artifacts,
      });
      uploadedForCleanup.push(uploaded);

      await insertMediaRowTx({
        sql,
        draftId: draft.id,
        userEmail: OPERATOR_EMAIL,
        mediaType,
        sortOrder: i,
        isPrimary: i === 0,
        maxTotal: settings.media.maxPosterMediaFiles,
        maxVideo: settings.media.maxPosterVideoFiles,
        uploaded,
      });
    }

    const result = await publishDraft(
      {
        sql,
        storage,
        options: {
          draftsBucket,
          postersBucket,
          dedupe: settings.dedupe,
        },
      },
      {
        draftId: draft.id,
        userEmail: OPERATOR_EMAIL,
      },
    );

    await purgeEventData();

    const fullUrl = result.event_url.startsWith("http")
      ? result.event_url
      : `${settings.services.siteUrl.replace(/\/$/, "")}${result.event_url}`;

    if (jsonOutput) {
      process.stdout.write(
        `${JSON.stringify({ status: "published", poster_id: result.poster_id, event_url: fullUrl, possible_duplicates: result.possible_duplicates })}\n`,
      );
    } else {
      process.stdout.write(`${fullUrl}\n`);
      for (const other of result.possible_duplicates) {
        process.stderr.write(
          `Possible duplicate at the same time: "${other.title}" at ${other.venue_name} (${other.poster_id})\n`,
        );
      }
    }
  } catch (err) {
    // Best-effort cleanup of transient draft + uploaded draft-bucket objects.
    await deleteDraftInTransaction(sql, draft.id, OPERATOR_EMAIL).catch(() => {});
    for (const u of uploadedForCleanup) {
      await cleanupOrphans(storage, draftsBucket, u).catch(() => {});
    }
    throw err;
  } finally {
    await closePool();
  }
}

async function runDelete(args: string[], jsonOutput: boolean): Promise<void> {
  const posterId = args[0];
  if (!posterId || !isUuid(posterId)) {
    throw new Error("Usage: lp-write.ts delete <poster_id> (must be a valid UUID)");
  }
  requireDatabaseUrl();

  const sql = getPool();
  try {
    const deleted = await sql.begin(async (tx) => {
      await tx.unsafe(`DELETE FROM entities WHERE poster_id = $1`, [posterId] as unknown as never[]);
      await tx.unsafe(`DELETE FROM poster_media WHERE poster_id = $1`, [posterId] as unknown as never[]);
      await tx.unsafe(`DELETE FROM events WHERE poster_id = $1`, [posterId] as unknown as never[]);
      const rows = (await tx.unsafe(
        `DELETE FROM posters WHERE poster_id = $1 RETURNING poster_id`,
        [posterId] as unknown as never[],
      )) as unknown as Array<{ poster_id: string }>;
      return rows[0]?.poster_id ?? null;
    });

    if (!deleted) {
      throw new Error(`Poster ${posterId} not found in Postgres.`);
    }
    await purgeEventData();

    if (jsonOutput) {
      process.stdout.write(
        `${JSON.stringify({ status: "deleted", poster_id: deleted })}\n`,
      );
    } else {
      process.stdout.write(`Deleted poster ${deleted}\n`);
    }
  } finally {
    await closePool();
  }
}

async function main(): Promise<void> {
  const rawArgs = process.argv.slice(2);
  const jsonOutput = rawArgs.includes("--json");
  const positional = rawArgs.filter((a) => a !== "--json");
  const [command, ...rest] = positional;

  if (!command || command === "--help" || command === "-h") {
    printUsage();
    return;
  }

  switch (command) {
    case "schema":
      process.stdout.write(`${JSON.stringify(eventInputJsonSchema(), null, 2)}\n`);
      return;
    case "publish":
      await runPublish(rest, jsonOutput);
      return;
    case "delete":
      await runDelete(rest, jsonOutput);
      return;
    case "purge":
      if (!(await purgeEventData())) process.exitCode = 1;
      return;
    default:
      throw new Error(`Unknown command: ${command}. Expected publish | delete | purge | schema.`);
  }
}

if (import.meta.main) {
  main().catch((err: unknown) => {
    const message = err instanceof Error ? err.message : String(err);
    process.stderr.write(`Error: ${message}\n`);
    process.exit(1);
  });
}
