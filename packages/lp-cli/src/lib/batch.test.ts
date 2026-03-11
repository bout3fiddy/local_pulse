import { mkdtemp, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { describe, expect, it } from "bun:test";

import { runBatchIngest } from "./batch";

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
});
