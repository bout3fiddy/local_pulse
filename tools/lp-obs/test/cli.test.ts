import { describe, expect, test } from "bun:test";
import { readFile } from "node:fs/promises";
import path from "node:path";

import { executeCli } from "../src/cli";
import { assertCommandResult } from "../src/core/result";

const FIXTURE_DIR = path.resolve(import.meta.dir, "../examples");

describe("cli contract", () => {
  test("doctor contract exits successfully", async () => {
    const execution = await executeCli(
      ["doctor", "contract", "--profile", "production", "--format", "json"],
      new Date("2026-03-12T12:00:00.000Z"),
    );

    expect(execution.exitCode).toBe(0);
    expect(execution.result.exit.classification).toBe("success");
    expect(execution.result.sections[0]?.id).toBe("contract");
  });

  test("doctor profile remains structured when env refs are missing", async () => {
    const execution = await executeCli(
      ["doctor", "profile", "--profile", "production", "--format", "json"],
      new Date("2026-03-12T12:00:00.000Z"),
    );

    expect(execution.result.kind).toBe("doctor");
    expect(execution.result.sections[0]?.id).toBe("profile");
  });

  test("fixtures match the command-result contract", async () => {
    const doctorFixture = JSON.parse(
      await readFile(path.join(FIXTURE_DIR, "doctor-contract-success.json"), "utf8"),
    );
    const reportFixture = JSON.parse(
      await readFile(path.join(FIXTURE_DIR, "report-infra-partial.json"), "utf8"),
    );
    const unavailableFixture = JSON.parse(
      await readFile(path.join(FIXTURE_DIR, "section-unavailable.json"), "utf8"),
    );

    expect(() => assertCommandResult(doctorFixture)).not.toThrow();
    expect(() => assertCommandResult(reportFixture)).not.toThrow();
    expect(doctorFixture).toMatchSnapshot("doctor-contract-success");
    expect(reportFixture).toMatchSnapshot("report-infra-partial");
    expect(unavailableFixture).toMatchSnapshot("section-unavailable");
  });

  test("usage errors map to exit code 30", async () => {
    const execution = await executeCli(["report", "infra"], new Date("2026-03-12T12:00:00.000Z"));
    expect(execution.exitCode).toBe(30);
    expect(execution.result.exit.classification).toBe("usageOrConfig");
  });
});
