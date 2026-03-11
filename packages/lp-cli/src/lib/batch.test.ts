import { mkdtemp, readFile, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { afterEach, describe, expect, it, mock } from "bun:test";

import { runBatchIngest } from "./batch";
import { CliApiError } from "./upload-client";

const ORIGINAL_FETCH = globalThis.fetch;

afterEach(() => {
  globalThis.fetch = ORIGINAL_FETCH;
});

describe("batch", () => {
  it("processes a dry-run manifest and writes no failed manifest on success", async () => {
    const directory = await mkdtemp(join(tmpdir(), "lp-cli-batch-"));
    const file = join(directory, "poster.jpg");
    const manifest = join(directory, "manifest.jsonl");

    await writeFile(file, "placeholder");
    await writeFile(
      manifest,
      `${JSON.stringify({ file: "./poster.jpg", city: "Amsterdam", title: "Test Event" })}\n`,
    );

    const result = await runBatchIngest({
      apiUrl: "https://localpulse.nl",
      token: "",
      manifestPath: manifest,
      concurrency: 3,
      dryRun: true,
    });

    expect(result.batch_summary).toEqual({
      total: 1,
      succeeded: 1,
      failed: 0,
      failed_manifest_path: null,
    });
    expect(result.results).toHaveLength(1);
    expect(result.results[0]).toMatchObject({
      file,
      ok: true,
      response: {
        dry_run: true,
        valid: true,
      },
    });
  });

  it("writes failed manifests beside the source manifest using the manifest stem", async () => {
    const directory = await mkdtemp(join(tmpdir(), "lp-cli-batch-"));
    const manifest = join(directory, "amsterdam.jsonl");

    await writeFile(
      manifest,
      `${JSON.stringify({ file: "./missing.jpg", city: "Amsterdam" })}\n`,
    );

    const result = await runBatchIngest({
      apiUrl: "https://localpulse.nl",
      token: "",
      manifestPath: manifest,
      concurrency: 1,
      dryRun: true,
    });

    const failedManifestPath = join(directory, "amsterdam-failed.jsonl");
    expect(result.batch_summary).toEqual({
      total: 1,
      succeeded: 0,
      failed: 1,
      failed_manifest_path: failedManifestPath,
    });
    expect(result.next).toEqual([`lp ingest --batch ${failedManifestPath}`]);
    expect(await readFile(failedManifestPath, "utf8")).toBe(
      `${JSON.stringify({ file: join(directory, "missing.jpg"), city: "Amsterdam" })}\n`,
    );
  });

  it("aborts the batch when the API rejects the token", async () => {
    const directory = await mkdtemp(join(tmpdir(), "lp-cli-batch-"));
    const file = join(directory, "poster.jpg");
    const manifest = join(directory, "manifest.jsonl");

    await writeFile(file, "placeholder");
    await writeFile(
      manifest,
      `${JSON.stringify({ file: "./poster.jpg", city: "Amsterdam" })}\n`,
    );

    globalThis.fetch = mock(async () => {
      return new Response(
        JSON.stringify({
          detail: "Invalid CLI token",
        }),
        { status: 401, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    await expect(
      runBatchIngest({
        apiUrl: "https://localpulse.nl",
        token: "lp_cli_11111111-1111-4111-8111-111111111111_secret",
        manifestPath: manifest,
        concurrency: 1,
      }),
    ).rejects.toBeInstanceOf(CliApiError);
  });
});
