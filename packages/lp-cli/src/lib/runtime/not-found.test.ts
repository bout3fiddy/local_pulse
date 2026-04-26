import { afterEach, beforeEach, describe, expect, test } from "bun:test";

import { reportDraftNotFound, reportEventNotFound } from "./not-found";
import { StreamCollector } from "../test-fixtures";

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
  test("human mode: stderr block names the ID, bans substitution, sets exit 6", () => {
    const stderr = new StreamCollector();
    const stdout = new StreamCollector();
    reportDraftNotFound(DRAFT_ID, {
      jsonOutput: false,
      stderr: stderr.asStream(),
      stdout: stdout.asStream(),
    });

    const text = stderr.text();
    expect(text).toContain(DRAFT_ID);
    expect(text).toContain("DO NOT substitute a different draft ID");
    expect(text).toContain("Exit code 6");
    expect(stdout.text()).toBe("");
    expect(process.exitCode).toBe(6);
  });

  test("json mode: stdout emits a single frame with status/code/next_action, sets exit 6", () => {
    const stderr = new StreamCollector();
    const stdout = new StreamCollector();
    reportDraftNotFound(DRAFT_ID, {
      jsonOutput: true,
      stderr: stderr.asStream(),
      stdout: stdout.asStream(),
    });

    expect(stderr.text()).toBe("");
    const output = stdout.text().trim();
    expect(output.split("\n").length).toBe(1);
    const frame = JSON.parse(output);
    expect(frame).toMatchObject({
      status: "failure",
      code: "draft_not_found",
      draft_id: DRAFT_ID,
      exit_code: 6,
      next_action: { action: "ask_human", reason: "id_unknown" },
    });
    expect(process.exitCode).toBe(6);
  });
});

describe("reportEventNotFound", () => {
  const POSTER_ID = "e3dfe1c2-0000-4000-8000-000000000001";

  test("json mode: envelope carries code=not_found, poster_id, exit 6", () => {
    const stderr = new StreamCollector();
    const stdout = new StreamCollector();
    reportEventNotFound(POSTER_ID, {
      jsonOutput: true,
      stderr: stderr.asStream(),
      stdout: stdout.asStream(),
    });

    expect(stderr.text()).toBe("");
    const frame = JSON.parse(stdout.text().trim());
    expect(frame).toMatchObject({
      status: "failure",
      code: "not_found",
      poster_id: POSTER_ID,
      exit_code: 6,
      next_action: { action: "ask_human", reason: "id_unknown" },
    });
    expect(process.exitCode).toBe(6);
  });

  test("human mode: stderr names the event, sets exit 6", () => {
    const stderr = new StreamCollector();
    const stdout = new StreamCollector();
    reportEventNotFound(POSTER_ID, {
      jsonOutput: false,
      stderr: stderr.asStream(),
      stdout: stdout.asStream(),
    });

    expect(stdout.text()).toBe("");
    expect(stderr.text()).toContain(POSTER_ID);
    expect(stderr.text()).toContain("Exit code 6");
    expect(process.exitCode).toBe(6);
  });
});
