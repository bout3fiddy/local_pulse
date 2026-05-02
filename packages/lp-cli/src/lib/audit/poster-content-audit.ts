/**
 * Poster-content audit — structural quality gate that runs before draft
 * creation and before media upload, on every `<media>` path passed to
 * `publish` and `drafts create`.
 *
 * Five blocking detection vectors, ordered cheapest-first so videos
 * never pay for image-only checks:
 *
 *   1. `file_size_floor`    — bytes < `MEDIA_POLICY.minImageBytes`
 *                              (image) or `.minVideoBytes` (video).
 *   2. `placeholder_hash`   — sha256 in the seeded blocklist.
 *   3. `dimension_floor`    — width or height < 600 px (images only).
 *   4. `aspect_ratio`       — `max/min > 4` (images only).
 *   5. `session_reuse`      — same sha256 used as a primary poster within
 *                              a 7-day rolling window.
 *
 * The audit returns one finding per failed vector per file. Callers map
 * the findings into the v2 `--json` failure envelope (`code:
 * "poster_slop"`, `next_action: { action: "fix_poster", … }`) on
 * `publish`; `drafts create` warns instead of blocking.
 *
 * Each vector is a pure function `(record) => Finding | null` so the
 * caller composes them without an internal framework. The audit is
 * bun-native, reuses `node:fs/promises` and `node:crypto`, and parses
 * image dimensions from format headers (no native deps, no `sharp`).
 */

import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { extname, resolve } from "node:path";

import {
  MEDIA_POLICY,
  isImageExtension,
  isVideoExtension,
} from "@localpulse/api-contracts";

import { isKnownPlaceholderHash } from "./poster-placeholder-hashes";
import { recordPosterHashUsage, type RecentHashEntry } from "./poster-session-log";

/** Maximum poster aspect ratio (`max(w,h) / min(w,h)`). */
const MAX_POSTER_ASPECT_RATIO = 4;

/**
 * One blocking finding from the audit. Mirrors the editorial-audit
 * `AuditFinding` shape (`field` / `message` / `action`) and adds the
 * structural metadata agents key off in `--json` output.
 */
export interface PosterAuditFinding {
  readonly field: "poster" | "extra_media";
  readonly vector: PosterAuditVector;
  readonly message: string;
  readonly action: string;
  readonly file: string;
  /** The single "dominant" reason for the next_action when this finding wins. */
  readonly reason: PosterAuditReason;
  /** Numeric / hash details so agents can render their own remedies. */
  readonly observed?: number;
  readonly minimum?: number;
  readonly maximum?: number;
  readonly width?: number;
  readonly height?: number;
  readonly sha256?: string;
}

export type PosterAuditVector =
  | "file_size_floor"
  | "file_size_ceiling"
  | "placeholder_hash"
  | "dimension_floor"
  | "aspect_ratio"
  | "session_reuse";

export type PosterAuditReason =
  | "too_small"
  | "too_large"
  | "placeholder_hash"
  | "dimension_floor"
  | "aspect_ratio"
  | "session_reuse";

export type PosterMediaKind = "image" | "video";

/** A poster file resolved to its bytes + sha256 + media kind. */
export interface ResolvedPosterFile {
  readonly path: string;
  readonly bytes: Buffer;
  readonly sha256Hex: string;
  readonly kind: PosterMediaKind;
  readonly ext: string;
  readonly isPrimary: boolean;
}

/** Floor metadata bundled onto the dominant `next_action.floor` payload. */
export interface PosterAuditFloor {
  readonly bytes?: number;
  readonly width?: number;
  readonly height?: number;
}

export interface PosterAuditResult {
  readonly findings: PosterAuditFinding[];
  /** The dominant reason — picked by ordering when multiple vectors fire. */
  readonly dominantReason: PosterAuditReason | null;
  readonly dominantFile: string | null;
  readonly floor: PosterAuditFloor | null;
  /** Resolved file metadata (bytes + sha256), threaded back so the caller
   *  doesn't re-read the primary off disk for the upload step. */
  readonly resolved: ResolvedPosterFile[];
}

/** Configuration the audit needs at runtime. Kept as args (not module
 *  state) so tests can exercise the vectors deterministically. */
export interface PosterAuditOptions {
  /** Recent (`hash`, `path`, `timestamp`) entries used by vector 5. */
  readonly recentHashes?: readonly RecentHashEntry[];
  /** Whether to record each primary poster's hash to the persistent
   *  session log on success. Defaults to true; tests can disable. */
  readonly recordSession?: boolean;
  /** sha256 of the canonicalised event data for the current invocation.
   *  When supplied, vector 5 (`session_reuse`) treats a prior log entry
   *  with the same `eventHash` as a retry of the same event and does
   *  not block — preserving the documented `events publish` retry
   *  idempotency contract. A different `eventHash` (the spam pattern)
   *  still blocks. Old log entries without `eventHash` block as before. */
  readonly eventHash?: string;
}

/** Vector ordering used to pick the dominant `next_action.reason` when
 *  multiple vectors fire on the same input. Earlier wins. */
const VECTOR_PRIORITY: readonly PosterAuditReason[] = [
  "placeholder_hash",
  "too_small",
  "too_large",
  "dimension_floor",
  "aspect_ratio",
  "session_reuse",
];

const REASON_ORDER: ReadonlyMap<PosterAuditReason, number> = new Map(
  VECTOR_PRIORITY.map((r, i) => [r, i] as const),
);

/**
 * Resolve a media path to its bytes + sha256 + media kind. Reads the
 * file once so the audit can reuse the bytes for the upload step.
 */
export async function resolvePosterFile(
  path: string,
  isPrimary: boolean,
): Promise<ResolvedPosterFile> {
  if (!path?.trim()) {
    throw new Error("Media path is empty.");
  }
  const ext = extname(path).toLowerCase();
  let kind: PosterMediaKind;
  if (isImageExtension(ext)) {
    kind = "image";
  } else if (isVideoExtension(ext)) {
    kind = "video";
  } else {
    throw new Error(
      `Unsupported media extension: \`${ext}\` for \`${path}\`. Expected JPEG/PNG/WebP/GIF or MP4/MOV/WebM/M4V.`,
    );
  }
  let bytes: Buffer;
  try {
    bytes = await readFile(path);
  } catch (err) {
    if ((err as NodeJS.ErrnoException).code === "ENOENT") {
      throw new Error(`File not found: ${path}`);
    }
    throw err;
  }
  const sha256Hex = createHash("sha256").update(bytes).digest("hex");
  return { path, bytes, sha256Hex, kind, ext, isPrimary };
}

/** Decode width/height from a JPEG/PNG/WebP/GIF header, or return null
 *  when the header is unrecognised (e.g. truncated bytes or unsupported
 *  format variant). The CLI accepts only the four formats, so the null
 *  branch is rare; the audit treats null as "skip dimension checks for
 *  this file" rather than blocking. */
export function readImageDimensions(
  bytes: Uint8Array,
): { width: number; height: number } | null {
  if (bytes.length < 24) return null;
  // PNG: 89 50 4E 47 0D 0A 1A 0A then IHDR chunk at byte 8 (length=13).
  // Width is bytes 16..19, height is 20..23 (big-endian).
  if (
    bytes[0] === 0x89 &&
    bytes[1] === 0x50 &&
    bytes[2] === 0x4e &&
    bytes[3] === 0x47
  ) {
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    return { width: view.getUint32(16), height: view.getUint32(20) };
  }
  // GIF: "GIF87a" / "GIF89a", then little-endian 16-bit width / height.
  if (
    bytes[0] === 0x47 &&
    bytes[1] === 0x49 &&
    bytes[2] === 0x46 &&
    bytes[3] === 0x38
  ) {
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    return { width: view.getUint16(6, true), height: view.getUint16(8, true) };
  }
  // WebP: "RIFF" .... "WEBP" then a chunk header (VP8 / VP8L / VP8X).
  if (
    bytes[0] === 0x52 &&
    bytes[1] === 0x49 &&
    bytes[2] === 0x46 &&
    bytes[3] === 0x46 &&
    bytes[8] === 0x57 &&
    bytes[9] === 0x45 &&
    bytes[10] === 0x42 &&
    bytes[11] === 0x50
  ) {
    return readWebpDimensions(bytes);
  }
  // JPEG: starts with 0xFF 0xD8. Walk the marker chain to a SOFn.
  if (bytes[0] === 0xff && bytes[1] === 0xd8) {
    return readJpegDimensions(bytes);
  }
  return null;
}

function readJpegDimensions(
  bytes: Uint8Array,
): { width: number; height: number } | null {
  let i = 2;
  while (i + 9 < bytes.length) {
    if (bytes[i] !== 0xff) return null;
    let marker = bytes[i + 1]!;
    // Skip filler 0xFF bytes between markers.
    while (marker === 0xff && i + 1 < bytes.length) {
      i++;
      marker = bytes[i + 1]!;
    }
    i += 2;
    // Standalone markers carry no segment length — RST0..RST7, SOI, EOI, TEM.
    if (
      marker === 0xd8 ||
      marker === 0xd9 ||
      (marker >= 0xd0 && marker <= 0xd7) ||
      marker === 0x01
    ) {
      continue;
    }
    if (i + 1 >= bytes.length) return null;
    const segLen = (bytes[i]! << 8) | bytes[i + 1]!;
    // JPEG spec: segLen counts itself, so it is always ≥ 2. A crafted
    // file with segLen < 2 would never advance `i` and would wedge the
    // walker; bail out as unparseable.
    if (segLen < 2) return null;
    const isSofN =
      marker >= 0xc0 &&
      marker <= 0xcf &&
      marker !== 0xc4 &&
      marker !== 0xc8 &&
      marker !== 0xcc;
    if (isSofN) {
      if (i + 7 >= bytes.length) return null;
      const height = (bytes[i + 3]! << 8) | bytes[i + 4]!;
      const width = (bytes[i + 5]! << 8) | bytes[i + 6]!;
      return { width, height };
    }
    i += segLen;
  }
  return null;
}

function readWebpDimensions(
  bytes: Uint8Array,
): { width: number; height: number } | null {
  // The fourCC at bytes 12..15 selects the variant.
  const fourCC = String.fromCharCode(bytes[12]!, bytes[13]!, bytes[14]!, bytes[15]!);
  if (fourCC === "VP8 ") {
    // Lossy: width/height are bytes 26..29 (14-bit each, little-endian),
    // masked to drop the scale flags in the high bits.
    if (bytes.length < 30) return null;
    const w = (bytes[26]! | (bytes[27]! << 8)) & 0x3fff;
    const h = (bytes[28]! | (bytes[29]! << 8)) & 0x3fff;
    return { width: w, height: h };
  }
  if (fourCC === "VP8L") {
    // Lossless: 4-byte signature 0x2f, then 14+14 bits packed across 4 bytes.
    if (bytes.length < 25) return null;
    const b0 = bytes[21]!;
    const b1 = bytes[22]!;
    const b2 = bytes[23]!;
    const b3 = bytes[24]!;
    const width = 1 + (((b1 & 0x3f) << 8) | b0);
    const height = 1 + (((b3 & 0x0f) << 10) | (b2 << 2) | ((b1 & 0xc0) >> 6));
    return { width, height };
  }
  if (fourCC === "VP8X") {
    // Extended: width-1 / height-1 packed as 24-bit little-endian at
    // bytes 24..29.
    if (bytes.length < 30) return null;
    const w = 1 + (bytes[24]! | (bytes[25]! << 8) | (bytes[26]! << 16));
    const h = 1 + (bytes[27]! | (bytes[28]! << 8) | (bytes[29]! << 16));
    return { width: w, height: h };
  }
  return null;
}

function posterField(file: ResolvedPosterFile): "poster" | "extra_media" {
  return file.isPrimary ? "poster" : "extra_media";
}

/** Lower + upper byte bounds for a poster file. The lower bound
 * catches placeholder stubs / truncated uploads; the upper bound
 * matches the publish endpoint's hard cap so "lint clean" implies
 * "publishable". */
function vectorFileSizeBound(
  file: ResolvedPosterFile,
  bound: "floor" | "ceiling",
): PosterAuditFinding | null {
  const observed = file.bytes.byteLength;
  if (bound === "floor") {
    const minimum =
      file.kind === "image" ? MEDIA_POLICY.minImageBytes : MEDIA_POLICY.minVideoBytes;
    if (observed >= minimum) return null;
    return {
      field: posterField(file),
      vector: "file_size_floor",
      reason: "too_small",
      file: file.path,
      observed,
      minimum,
      message: `Poster is ${formatBytes(observed)}, below the ${formatBytes(minimum)} content-quality floor.`,
      action:
        "Replace with the actual event poster (≥20 KB, ≥600×600). If no real poster exists, do not retry — return to the source and ask the human.",
    };
  }
  const maximum =
    file.kind === "image" ? MEDIA_POLICY.maxImageBytes : MEDIA_POLICY.maxVideoBytes;
  if (observed <= maximum) return null;
  return {
    field: posterField(file),
    vector: "file_size_ceiling",
    reason: "too_large",
    file: file.path,
    observed,
    maximum,
    message: `Poster is ${formatBytes(observed)}, above the ${formatBytes(maximum)} publish cap.`,
    action:
      file.kind === "image"
        ? "Resample to fit (try `sips --resampleWidth 1800 input.jpg --out output.jpg`, or your image tool of choice). The publish endpoint enforces this same cap — lint catches it earlier so retries don't waste a round trip."
        : "Re-encode at a lower bitrate. The publish endpoint rejects videos above this cap.",
  };
}

function vectorPlaceholderHash(file: ResolvedPosterFile): PosterAuditFinding | null {
  if (!isKnownPlaceholderHash(file.sha256Hex)) return null;
  return {
    field: posterField(file),
    vector: "placeholder_hash",
    reason: "placeholder_hash",
    file: file.path,
    sha256: file.sha256Hex,
    message:
      "Poster sha256 matches a known CLI-placeholder fixture (ImageMagick grayscale stub).",
    action:
      "This is a throwaway image. Get the actual event poster from the source — do not retry with another stub.",
  };
}

function vectorDimensionFloor(
  file: ResolvedPosterFile,
  dims: { width: number; height: number } | null,
): PosterAuditFinding | null {
  if (file.kind !== "image" || !dims) return null;
  const minimum = MEDIA_POLICY.minImageDimension;
  const shorter = Math.min(dims.width, dims.height);
  if (shorter >= minimum) return null;
  return {
    field: posterField(file),
    vector: "dimension_floor",
    reason: "dimension_floor",
    file: file.path,
    width: dims.width,
    height: dims.height,
    minimum,
    message: `Poster is ${dims.width}×${dims.height}; shorter side ${shorter} px is below the ${minimum} px floor.`,
    action:
      "Source a higher-resolution poster (≥600 px short side). Upscaling a 200-px scan does not count.",
  };
}

function vectorAspectRatio(
  file: ResolvedPosterFile,
  dims: { width: number; height: number } | null,
): PosterAuditFinding | null {
  if (file.kind !== "image" || !dims) return null;
  const longer = Math.max(dims.width, dims.height);
  const shorter = Math.min(dims.width, dims.height);
  if (shorter === 0) return null;
  const ratio = longer / shorter;
  if (ratio <= MAX_POSTER_ASPECT_RATIO) return null;
  return {
    field: posterField(file),
    vector: "aspect_ratio",
    reason: "aspect_ratio",
    file: file.path,
    width: dims.width,
    height: dims.height,
    message: `Poster aspect ratio ${ratio.toFixed(2)}:1 (${dims.width}×${dims.height}) — that's a banner / strip, not a poster.`,
    action:
      "Replace with a poster-shaped image (aspect ≤ 4:1). Stage banners and 200×200 icons are not posters.",
  };
}

async function vectorSessionReuse(
  file: ResolvedPosterFile,
  recent: readonly RecentHashEntry[],
  currentEventHash: string | undefined,
): Promise<PosterAuditFinding | null> {
  if (!file.isPrimary) return null;
  const matches = recent.filter((entry) => entry.hash === file.sha256Hex);
  if (matches.length === 0) return null;

  // Walk every matching entry. A single valid (non-stale, non-self-
  // reference, different-eventHash) entry is enough to fire — we
  // can't skip the whole rule on the first stale match. There is
  // no per-invocation override; recurring residencies must use
  // unique poster crops / dates, or accept the block.
  let firstValidPath: string | null = null;
  for (const prior of matches) {
    // Self-reference: same on-disk file is a retry, not spam reuse.
    if (prior.path && resolve(prior.path) === resolve(file.path)) continue;
    // Backend collision-reuse path is the source of truth for retry
    // idempotency: same eventHash on a prior entry → that's a retry,
    // not spam.
    if (currentEventHash && prior.eventHash && prior.eventHash === currentEventHash) {
      continue;
    }
    // Cache verification: re-hash the prior file from disk and skip
    // on mismatch (the JSONL log drifted). Unreadable / missing
    // files count as "no evidence the cache is wrong" — they still
    // count as a valid match.
    if (prior.path) {
      try {
        const priorBytes = await readFile(prior.path);
        const priorHashOnDisk = createHash("sha256").update(priorBytes).digest("hex");
        if (priorHashOnDisk !== prior.hash) continue;
      } catch {
        // Unreadable — treat as still-valid and fire.
      }
    }
    firstValidPath = prior.path ?? "unknown";
    break;
  }
  if (firstValidPath === null) return null;
  return {
    field: "poster",
    vector: "session_reuse",
    reason: "session_reuse",
    file: file.path,
    sha256: file.sha256Hex,
    message: `Poster sha256 already used as a primary poster within the last 7 days (prior draft: ${firstValidPath}).`,
    action:
      "Use a unique poster per event. Recurring residencies should crop, recolour, or re-shoot per occurrence — there is no waiver flag.",
  };
}

/**
 * Run the audit on resolved poster files. The caller is expected to have
 * read each file once via `resolvePosterFile`; the audit reuses the
 * bytes (no extra IO).
 *
 * The full result includes one `PosterAuditFinding` per failed vector.
 * `dominantReason` / `dominantFile` / `floor` are the values the failure
 * envelope folds into the top-level `next_action`.
 */
export async function auditPosterContent(
  files: readonly ResolvedPosterFile[],
  options: PosterAuditOptions = {},
): Promise<PosterAuditResult> {
  const findings: PosterAuditFinding[] = [];
  const recent = options.recentHashes ?? [];
  for (const file of files) {
    const sizeFinding = vectorFileSizeBound(file, "floor");
    if (sizeFinding) findings.push(sizeFinding);
    const sizeMaxFinding = vectorFileSizeBound(file, "ceiling");
    if (sizeMaxFinding) findings.push(sizeMaxFinding);
    const hashFinding = vectorPlaceholderHash(file);
    if (hashFinding) findings.push(hashFinding);
    if (file.kind === "image") {
      const dims = readImageDimensions(file.bytes);
      const dimFinding = vectorDimensionFloor(file, dims);
      if (dimFinding) findings.push(dimFinding);
      const aspectFinding = vectorAspectRatio(file, dims);
      if (aspectFinding) findings.push(aspectFinding);
    }
    const reuseFinding = await vectorSessionReuse(file, recent, options.eventHash);
    if (reuseFinding) findings.push(reuseFinding);
  }
  const dominant = pickDominant(findings);
  return {
    findings,
    dominantReason: dominant?.reason ?? null,
    dominantFile: dominant?.file ?? null,
    floor: buildFloorPayload(findings, dominant?.reason ?? null),
    resolved: [...files],
  };
}

function pickDominant(
  findings: readonly PosterAuditFinding[],
): PosterAuditFinding | null {
  let best: PosterAuditFinding | null = null;
  let bestRank = Number.POSITIVE_INFINITY;
  for (const f of findings) {
    const rank = REASON_ORDER.get(f.reason) ?? Number.POSITIVE_INFINITY;
    if (rank < bestRank) {
      best = f;
      bestRank = rank;
    }
  }
  return best;
}

function buildFloorPayload(
  findings: readonly PosterAuditFinding[],
  dominant: PosterAuditReason | null,
): PosterAuditFloor | null {
  if (dominant === "too_small") {
    const target = findings.find((f) => f.reason === "too_small");
    return target?.minimum != null ? { bytes: target.minimum } : null;
  }
  if (dominant === "dimension_floor") {
    const target = findings.find((f) => f.reason === "dimension_floor");
    return target?.minimum != null
      ? { width: target.minimum, height: target.minimum }
      : null;
  }
  return null;
}

function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  const kb = n / 1024;
  if (kb < 100) return `${kb.toFixed(1)} KB`;
  if (kb < 1024) return `${Math.round(kb)} KB`;
  const mb = kb / 1024;
  return `${mb.toFixed(1)} MB`;
}

/**
 * After a successful audit, append the primary poster's hash to the
 * persistent session log so subsequent invocations can detect reuse.
 * Extras are not recorded — only the primary poster carries the
 * editorial signature of "this is the event's image".
 *
 * `eventHash` is the canonicalised event-data fingerprint for the
 * current invocation. Storing it lets a later run distinguish a legit
 * retry of the same event (skip session_reuse) from a spam pattern
 * (different event, same poster — still blocked).
 */
export async function recordPostAuditSession(
  files: readonly ResolvedPosterFile[],
  eventHash?: string,
): Promise<void> {
  const primary = files.find((f) => f.isPrimary);
  if (!primary) return;
  await recordPosterHashUsage(primary.sha256Hex, primary.path, eventHash);
}

/**
 * Deterministic sha256 fingerprint of an event-data payload. Used to
 * tie a recorded primary-poster hash to the specific event it was
 * published against, so the session-reuse vector can let retries
 * through while still blocking spam reuse on a different event.
 *
 * Object keys are sorted recursively so two semantically equal payloads
 * always hash the same regardless of property order.
 */
export function computeEventHash(eventData: unknown): string {
  return createHash("sha256").update(canonicalJsonStringify(eventData)).digest("hex");
}

function canonicalJsonStringify(value: unknown): string {
  if (value === null || typeof value !== "object") {
    return JSON.stringify(value);
  }
  if (Array.isArray(value)) {
    return `[${value.map((v) => canonicalJsonStringify(v)).join(",")}]`;
  }
  const obj = value as Record<string, unknown>;
  const keys = Object.keys(obj).sort();
  const parts = keys.map(
    (k) => `${JSON.stringify(k)}:${canonicalJsonStringify(obj[k])}`,
  );
  return `{${parts.join(",")}}`;
}
