/**
 * Unit tests for `shared/video-transcoder.ts`.
 *
 * Uses a fake `spawn` to keep these tests hermetic — no ffmpeg binary
 * required. The integration test in `tests/routes/drafts/media.test.ts`
 * and the smoke fixture covers the real-ffmpeg path.
 */

import { describe, expect, test } from "bun:test";

import {
  DEFAULT_POSTER_FRAME_TIMEOUT_MS,
  DEFAULT_TRANSCODE_TIMEOUT_MS,
  extractPosterFrame,
  SKIP_TRANSCODE_MAX_BYTES,
  transcodeVideo,
  VideoTranscodeError,
  VideoTranscodeSizeError,
  type FfmpegSpawn,
  type SpawnResult,
} from "../../src/shared/video-transcoder";

const NULL_CONTENT_TYPE = null as string | null;

function makeSpawn(result: Partial<SpawnResult>): {
  spawn: FfmpegSpawn;
  calls: { cmd: string[]; stdin: Uint8Array | null; timeoutMs: number }[];
} {
  const calls: { cmd: string[]; stdin: Uint8Array | null; timeoutMs: number }[] = [];
  const spawn: FfmpegSpawn = async (cmd, stdin, timeoutMs) => {
    calls.push({ cmd, stdin, timeoutMs });
    return {
      stdout: result.stdout ?? new Uint8Array(),
      stderr: result.stderr ?? "",
      exitCode: result.exitCode ?? 0,
    };
  };
  return { spawn, calls };
}

describe("transcodeVideo", () => {
  const baseOpts = {
    ffmpegPath: "ffmpeg",
    maxWidth: 720,
    maxHeight: 1080,
    crf: 28,
    preset: "veryfast",
    audioBitrate: "128k",
    maxOutputBytes: 50 * 1024 * 1024,
  } as const;

  test("passes through when input is small mp4 (skip-transcode)", async () => {
    const input = new Uint8Array(1024);
    const { spawn, calls } = makeSpawn({});
    const result = await transcodeVideo(input, {
      ...baseOpts,
      inputContentType: "video/mp4",
      spawn,
    });
    expect(result.skipped).toBe(true);
    expect(result.output.byteLength).toBe(1024);
    // Fast path must not shell out.
    expect(calls).toHaveLength(0);
  });

  test("runs ffmpeg when content-type is NOT video/mp4", async () => {
    const input = new Uint8Array(1024);
    const payload = new Uint8Array([1, 2, 3, 4]);
    const { spawn, calls } = makeSpawn({ stdout: payload, exitCode: 0 });
    const result = await transcodeVideo(input, {
      ...baseOpts,
      inputContentType: "video/webm",
      spawn,
    });
    expect(result.skipped).toBe(false);
    expect(result.output).toEqual(Buffer.from(payload));
    expect(calls).toHaveLength(1);

    const cmd = calls[0]!.cmd;
    expect(cmd[0]).toBe("ffmpeg");
    expect(cmd).toContain("-c:v");
    expect(cmd).toContain("libx264");
    expect(cmd).toContain("-c:a");
    expect(cmd).toContain("aac");
    expect(cmd).toContain("-movflags");
    expect(cmd).toContain("+faststart");
    expect(cmd).toContain("-crf");
    expect(cmd).toContain("28");
    expect(cmd).toContain("-preset");
    expect(cmd).toContain("veryfast");
    expect(cmd).toContain("-b:a");
    expect(cmd).toContain("128k");
    expect(cmd).toContain("-pix_fmt");
    expect(cmd).toContain("yuv420p");
    expect(cmd).toContain("-map_metadata");
    expect(cmd).toContain("-1");
    // Scale expression embeds both dims.
    const scaleExpr = cmd.find((a) => a.startsWith("scale="));
    expect(scaleExpr).toContain("720");
    expect(scaleExpr).toContain("1080");
  });

  test("runs ffmpeg when input exceeds skip-transcode threshold", async () => {
    const big = new Uint8Array(SKIP_TRANSCODE_MAX_BYTES + 1);
    const { spawn, calls } = makeSpawn({
      stdout: new Uint8Array([7]),
      exitCode: 0,
    });
    const result = await transcodeVideo(big, {
      ...baseOpts,
      inputContentType: "video/mp4",
      spawn,
    });
    expect(result.skipped).toBe(false);
    expect(calls).toHaveLength(1);
  });

  test("throws VideoTranscodeError on non-zero exit", async () => {
    const { spawn } = makeSpawn({ exitCode: 1, stderr: "bad codec" });
    await expect(
      transcodeVideo(new Uint8Array(128), {
        ...baseOpts,
        inputContentType: "video/webm",
        spawn,
      }),
    ).rejects.toBeInstanceOf(VideoTranscodeError);
  });

  test("throws VideoTranscodeSizeError when output exceeds cap", async () => {
    const { spawn } = makeSpawn({
      stdout: new Uint8Array(10),
      exitCode: 0,
    });
    await expect(
      transcodeVideo(new Uint8Array(128), {
        ...baseOpts,
        inputContentType: "video/webm",
        maxOutputBytes: 5,
        spawn,
      }),
    ).rejects.toBeInstanceOf(VideoTranscodeSizeError);
  });

  test("uses default timeout when none provided", async () => {
    const { spawn, calls } = makeSpawn({ exitCode: 0, stdout: new Uint8Array(4) });
    await transcodeVideo(new Uint8Array(128), {
      ...baseOpts,
      inputContentType: "video/webm",
      spawn,
    });
    expect(calls[0]!.timeoutMs).toBe(DEFAULT_TRANSCODE_TIMEOUT_MS);
  });

  test("ignores content-type when value is null (falls back to transcode)", async () => {
    const { spawn, calls } = makeSpawn({ exitCode: 0, stdout: new Uint8Array(4) });
    const result = await transcodeVideo(new Uint8Array(128), {
      ...baseOpts,
      inputContentType: NULL_CONTENT_TYPE,
      spawn,
    });
    expect(result.skipped).toBe(false);
    expect(calls).toHaveLength(1);
  });
});

describe("extractPosterFrame", () => {
  test("returns stdout buffer on success", async () => {
    const png = new Uint8Array([0x89, 0x50, 0x4e, 0x47]);
    const { spawn, calls } = makeSpawn({ stdout: png, exitCode: 0 });
    const out = await extractPosterFrame(new Uint8Array(128), {
      ffmpegPath: "ffmpeg",
      offsetSeconds: 1.5,
      spawn,
    });
    expect(out).toEqual(Buffer.from(png));
    expect(calls).toHaveLength(1);
    const cmd = calls[0]!.cmd;
    expect(cmd).toContain("-ss");
    expect(cmd).toContain("1.5");
    expect(cmd).toContain("-vframes");
    expect(cmd).toContain("1");
  });

  test("falls back to -ss 0 when initial seek fails", async () => {
    let call = 0;
    const png = new Uint8Array([0x89, 0x50, 0x4e, 0x47]);
    const spawn: FfmpegSpawn = async (cmd) => {
      call += 1;
      if (call === 1) {
        return { stdout: new Uint8Array(), stderr: "seek past end", exitCode: 1 };
      }
      // Second call should use "-ss 0".
      const ssIndex = cmd.indexOf("-ss");
      expect(cmd[ssIndex + 1]).toBe("0");
      return { stdout: png, stderr: "", exitCode: 0 };
    };
    const out = await extractPosterFrame(new Uint8Array(128), {
      ffmpegPath: "ffmpeg",
      offsetSeconds: 10,
      spawn,
    });
    expect(out).toEqual(Buffer.from(png));
    expect(call).toBe(2);
  });

  test("throws when both attempts fail", async () => {
    const spawn: FfmpegSpawn = async () => ({
      stdout: new Uint8Array(),
      stderr: "corrupt",
      exitCode: 1,
    });
    await expect(
      extractPosterFrame(new Uint8Array(128), {
        ffmpegPath: "ffmpeg",
        offsetSeconds: 1,
        spawn,
      }),
    ).rejects.toBeInstanceOf(VideoTranscodeError);
  });

  test("uses default timeout", async () => {
    const { spawn, calls } = makeSpawn({ stdout: new Uint8Array(4), exitCode: 0 });
    await extractPosterFrame(new Uint8Array(128), {
      ffmpegPath: "ffmpeg",
      offsetSeconds: 0,
      spawn,
    });
    expect(calls[0]!.timeoutMs).toBe(DEFAULT_POSTER_FRAME_TIMEOUT_MS);
  });
});
