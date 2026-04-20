import { afterEach, beforeEach, describe, expect, test } from "bun:test";

import { reportDraftNotFound } from "./not-found";

class StreamCollector {
  readonly chunks: string[] = [];
  write = (chunk: unknown): boolean => {
    this.chunks.push(String(chunk));
    return true;
  };
  text(): string {
    return this.chunks.join("");
  }
}

const DRAFT_ID = "057d6e69-62bb-4c76-a137-41147bb83d26";
let previousExitCode: number | undefined;

beforeEach(() => {
  previousExitCode = process.exitCode;
  process.exitCode = 0;
});

afterEach(() => {
  process.exitCode = previousExitCode;
});

describe("reportDraftNotFound", () => {
  test("human mode: stderr block names the ID, bans substitution, sets exit 1", () => {
    const stderr = new StreamCollector();
    const stdout = new StreamCollector();
    reportDraftNotFound(DRAFT_ID, {
      jsonOutput: false,
      stderr: stderr as unknown as NodeJS.WritableStream,
      stdout: stdout as unknown as NodeJS.WritableStream,
    });

    const text = stderr.text();
    expect(text).toContain(DRAFT_ID);
    expect(text).toContain("DO NOT substitute a different draft ID");
    expect(text).toContain("Exit code 1");
    expect(stdout.text()).toBe("");
    expect(process.exitCode).toBe(1);
  });

  test("json mode: stdout emits a single frame with kind/remedy/exit_code, sets exit 1", () => {
    const stderr = new StreamCollector();
    const stdout = new StreamCollector();
    reportDraftNotFound(DRAFT_ID, {
      jsonOutput: true,
      stderr: stderr as unknown as NodeJS.WritableStream,
      stdout: stdout as unknown as NodeJS.WritableStream,
    });

    expect(stderr.text()).toBe("");
    const output = stdout.text().trim();
    expect(output.split("\n").length).toBe(1);
    const frame = JSON.parse(output);
    expect(frame).toMatchObject({
      ok: false,
      kind: "draft_not_found",
      draft_id: DRAFT_ID,
      exit_code: 1,
    });
    expect(typeof frame.remedy).toBe("string");
    expect(frame.remedy.toLowerCase()).toContain("do not substitute");
    expect(process.exitCode).toBe(1);
  });
});
