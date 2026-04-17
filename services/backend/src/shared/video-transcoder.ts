/**
 * Video transcoding + poster-frame extraction via ffmpeg.
 *
 * Python never shipped this path — `shared/settings.py` declared the knobs
 * but no code read them. The TS port fills the gap before cutover so every
 * uploaded video is:
 *   - normalized (H.264/AAC, capped dims, CRF 28, +faststart, metadata
 *     stripped),
 *   - accompanied by a WebP poster-frame preview fed through the existing
 *     `sharp` pipeline.
 *
 * All knobs are read from `src/config/env.ts` — this module takes the
 * resolved values as explicit options so tests can inject fakes. We shell
 * out via `Bun.spawn`; `Dockerfile.backend` installs the ffmpeg binary.
 */

export class VideoTranscodeError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "VideoTranscodeError";
  }
}

export class VideoTranscodeTimeoutError extends VideoTranscodeError {
  constructor(kind: "transcode" | "poster-frame") {
    super(`ffmpeg timed out during ${kind}`);
    this.name = "VideoTranscodeTimeoutError";
  }
}

export class VideoTranscodeSizeError extends VideoTranscodeError {
  constructor(size: number, limit: number) {
    super(`Transcoded video exceeds cap (${size} > ${limit} bytes)`);
    this.name = "VideoTranscodeSizeError";
  }
}

// ---------------------------------------------------------------------------
// Spawn abstraction — tests replace this with a fake so we don't need
// ffmpeg installed in the unit-test environment.
// ---------------------------------------------------------------------------

export interface SpawnResult {
  readonly stdout: Uint8Array;
  readonly stderr: string;
  readonly exitCode: number | null;
}

export type FfmpegSpawn = (
  cmd: string[],
  stdin: Uint8Array | null,
  timeoutMs: number,
) => Promise<SpawnResult>;

/** Production spawn implementation — shells out via Bun. */
export const realFfmpegSpawn: FfmpegSpawn = async (cmd, stdin, timeoutMs) => {
  const child = Bun.spawn({
    cmd,
    stdin: stdin ?? "ignore",
    stdout: "pipe",
    stderr: "pipe",
  });

  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    child.kill("SIGKILL");
  }, timeoutMs);

  try {
    const [stdoutBuf, stderrText, exitCode] = await Promise.all([
      new Response(child.stdout as ReadableStream<Uint8Array>).arrayBuffer(),
      new Response(child.stderr as ReadableStream<Uint8Array>).text(),
      child.exited,
    ]);
    if (timedOut) {
      throw new VideoTranscodeTimeoutError("transcode");
    }
    return {
      stdout: new Uint8Array(stdoutBuf),
      stderr: stderrText,
      exitCode,
    };
  } finally {
    clearTimeout(timer);
  }
};

// ---------------------------------------------------------------------------
// Transcode
// ---------------------------------------------------------------------------

export const DEFAULT_TRANSCODE_TIMEOUT_MS = 45_000;
export const DEFAULT_POSTER_FRAME_TIMEOUT_MS = 10_000;
// Any mp4 at-or-under this size AND already mp4-content-type is passed
// through unchanged. Fast path matches the plan — saves a full ffmpeg
// round trip on already-small uploads.
export const SKIP_TRANSCODE_MAX_BYTES = 5 * 1024 * 1024;

export interface TranscodeOptions {
  readonly ffmpegPath: string;
  readonly maxWidth: number;
  readonly maxHeight: number;
  readonly crf: number;
  readonly preset: string;
  readonly audioBitrate: string;
  readonly maxOutputBytes: number;
  readonly inputContentType?: string | null;
  readonly timeoutMs?: number;
  readonly spawn?: FfmpegSpawn;
}

export interface TranscodeResult {
  readonly output: Buffer;
  readonly skipped: boolean;
}

function normalizeContentType(value: string | null | undefined): string | null {
  if (!value) return null;
  return value.split(";", 1)[0]!.trim().toLowerCase();
}

function shouldSkipTranscode(
  input: Uint8Array,
  contentType: string | null,
): boolean {
  if (input.byteLength > SKIP_TRANSCODE_MAX_BYTES) return false;
  return contentType === "video/mp4";
}

/**
 * Normalize an uploaded video to H.264/AAC within the configured bounds.
 * Throws `VideoTranscodeError` subclasses on ffmpeg failure/timeout.
 *
 * Fast path: inputs already ≤5 MB AND `video/mp4` are returned unchanged
 * (flagged via `skipped: true`). Callers still upload the bytes as-is.
 */
export async function transcodeVideo(
  input: Uint8Array,
  options: TranscodeOptions,
): Promise<TranscodeResult> {
  const contentType = normalizeContentType(options.inputContentType);
  if (shouldSkipTranscode(input, contentType)) {
    return { output: Buffer.from(input), skipped: true };
  }

  const scaleExpr = `scale='min(${options.maxWidth},iw)':'min(${options.maxHeight},ih)':force_original_aspect_ratio=decrease`;
  const cmd = [
    options.ffmpegPath,
    "-y",
    "-hide_banner",
    "-loglevel",
    "error",
    "-i",
    "pipe:0",
    "-vf",
    scaleExpr,
    "-c:v",
    "libx264",
    "-crf",
    String(options.crf),
    "-preset",
    options.preset,
    "-pix_fmt",
    "yuv420p",
    "-c:a",
    "aac",
    "-b:a",
    options.audioBitrate,
    "-movflags",
    "+faststart",
    "-map_metadata",
    "-1",
    "-f",
    "mp4",
    "pipe:1",
  ];

  const spawn = options.spawn ?? realFfmpegSpawn;
  const timeoutMs = options.timeoutMs ?? DEFAULT_TRANSCODE_TIMEOUT_MS;
  const result = await spawn(cmd, input, timeoutMs);
  if (result.exitCode !== 0) {
    throw new VideoTranscodeError(
      `ffmpeg transcode failed (exit=${result.exitCode}): ${result.stderr.trim()}`,
    );
  }
  if (result.stdout.byteLength > options.maxOutputBytes) {
    throw new VideoTranscodeSizeError(
      result.stdout.byteLength,
      options.maxOutputBytes,
    );
  }
  const bytes = result.stdout;
  return {
    output: Buffer.from(bytes.buffer, bytes.byteOffset, bytes.byteLength),
    skipped: false,
  };
}

// ---------------------------------------------------------------------------
// Poster-frame extraction
// ---------------------------------------------------------------------------

export interface ExtractPosterOptions {
  readonly ffmpegPath: string;
  readonly offsetSeconds: number;
  readonly timeoutMs?: number;
  readonly spawn?: FfmpegSpawn;
}

function posterFrameCommand(ffmpegPath: string, offset: number): string[] {
  return [
    ffmpegPath,
    "-y",
    "-hide_banner",
    "-loglevel",
    "error",
    "-ss",
    String(offset),
    "-i",
    "pipe:0",
    "-vframes",
    "1",
    "-f",
    "image2pipe",
    "-vcodec",
    "png",
    "pipe:1",
  ];
}

/**
 * Decode a single PNG frame at `offsetSeconds`. Falls back to `-ss 0`
 * when the seek fails (short clips where the offset is past the end).
 * Throws on timeout or ffmpeg exit ≠ 0 after both attempts.
 */
export async function extractPosterFrame(
  input: Uint8Array,
  options: ExtractPosterOptions,
): Promise<Buffer> {
  const spawn = options.spawn ?? realFfmpegSpawn;
  const timeoutMs = options.timeoutMs ?? DEFAULT_POSTER_FRAME_TIMEOUT_MS;

  const tryOnce = async (offset: number): Promise<SpawnResult> => {
    const cmd = posterFrameCommand(options.ffmpegPath, offset);
    return spawn(cmd, input, timeoutMs);
  };

  const first = await tryOnce(options.offsetSeconds);
  if (first.exitCode === 0 && first.stdout.byteLength > 0) {
    const buf = first.stdout;
    return Buffer.from(buf.buffer, buf.byteOffset, buf.byteLength);
  }

  // Retry from frame 0 — seek-past-end produces either exit=0 with empty
  // stdout or a non-zero exit depending on ffmpeg build.
  if (options.offsetSeconds > 0) {
    const fallback = await tryOnce(0);
    if (fallback.exitCode === 0 && fallback.stdout.byteLength > 0) {
      const buf = fallback.stdout;
      return Buffer.from(buf.buffer, buf.byteOffset, buf.byteLength);
    }
    throw new VideoTranscodeError(
      `ffmpeg poster-frame failed: ${fallback.stderr.trim() || first.stderr.trim()}`,
    );
  }

  throw new VideoTranscodeError(
    `ffmpeg poster-frame failed: ${first.stderr.trim() || "empty output"}`,
  );
}
