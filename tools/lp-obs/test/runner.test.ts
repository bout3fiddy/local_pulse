import { describe, expect, test } from "bun:test";

import { bunCommandRunner } from "../src/core/runner";

describe("bunCommandRunner", () => {
  test("hard-kills a subprocess that ignores SIGTERM after timeout", async () => {
    const result = await bunCommandRunner.run({
      command: [
        process.execPath,
        "-e",
        "process.on('SIGTERM', () => {}); setInterval(() => {}, 1000);",
      ],
      timeoutMs: 50,
      killGraceMs: 20,
    });

    expect(result.timedOut).toBe(true);
    expect(result.exitCode).not.toBe(0);
    expect(result.durationMs).toBeLessThan(2_000);
  });
});
