import { describe, expect, test } from "bun:test";

import { executeCli } from "../src/cli";
import { assertCommandResult } from "../src/core/result";

const DOCTOR_FIXTURE = {
  available: true,
  context: {
    commandPath: ["doctor", "contract"],
    invokedAt: "2026-03-12T12:00:00.000Z",
    options: {
      backend: "auto",
      depth: "standard",
      format: "json",
      strict: false,
      timeoutSeconds: 30,
    },
    profile: {
      name: "production",
      path: "tools/lp-obs/profiles/production.json",
      source: "file",
      timezone: "Europe/Amsterdam",
    },
    schemaVersion: "1.0.0",
    window: {
      compareMode: "none",
      compareWindow: null,
      end: null,
      label: null,
      start: null,
      strategy: "not-applicable",
      timezone: "Europe/Amsterdam",
    },
  },
  data: {
    exitCodes: {
      hardFailure: 20,
      partial: 10,
      success: 0,
      usageOrConfig: 30,
    },
  },
  errors: [],
  exit: {
    classification: "success",
    code: 0,
    summary: "All requested sections completed successfully.",
  },
  freshness: {
    maxAgeSeconds: 0,
    observedAt: "2026-03-12T12:00:00.000Z",
    status: "fresh",
    summary: "Contract generated from the local repository state.",
  },
  kind: "doctor",
  sections: [
    {
      available: true,
      backend: "local",
      data: {
        commandTree: {
          doctor: {
            subcommands: {
              contract: {
                status: "implemented",
                summary: "Emit the typed contract and exit-code policy",
              },
            },
            summary: "Validate lp-obs contract, profile health, and local prerequisites",
          },
        },
      },
      errors: [],
      freshness: {
        maxAgeSeconds: 0,
        observedAt: "2026-03-12T12:00:00.000Z",
        status: "fresh",
        summary: "Derived directly from checked-in command and contract definitions.",
      },
      id: "contract",
      source: "lp-obs-contract",
      status: "ok",
      summary: "Typed command tree, global flags, exit-code policy, and profile path resolved.",
      title: "CLI contract",
      warnings: [],
    },
  ],
  summary: "lp-obs contract is available and versioned.",
  warnings: [],
};

const REPORT_FIXTURE = {
  available: false,
  context: {
    commandPath: ["report", "infra"],
    invokedAt: "2026-03-12T12:00:00.000Z",
    options: {
      backend: "auto",
      depth: "standard",
      format: "json",
      strict: false,
      timeoutSeconds: 30,
    },
    profile: {
      name: "production",
      path: "tools/lp-obs/profiles/production.json",
      source: "file",
      timezone: "Europe/Amsterdam",
    },
    schemaVersion: "1.0.0",
    window: {
      compareMode: "previous",
      compareWindow: {
        end: "2026-03-12T06:00:00.000Z",
        label: "2026-03-12T01:00:00.000Z -> 2026-03-12T06:00:00.000Z (Europe/Amsterdam)",
        start: "2026-03-12T01:00:00.000Z",
      },
      end: "2026-03-12T11:00:00.000Z",
      label: "2026-03-12T06:00:00.000Z -> 2026-03-12T11:00:00.000Z (Europe/Amsterdam)",
      start: "2026-03-12T06:00:00.000Z",
      strategy: "complete",
      timezone: "Europe/Amsterdam",
    },
  },
  data: {
    defaultServices: ["frontend", "enrichment-worker", "queue-worker"],
    healthChecks: [
      {
        expectedStatus: 200,
        id: "public-runtime-health",
        label: "Public runtime /health",
        url: "https://localpulse.nl/health",
      },
    ],
  },
  errors: [],
  exit: {
    classification: "partial",
    code: 10,
    summary: "One or more sections were unavailable or returned warnings.",
  },
  freshness: {
    maxAgeSeconds: null,
    observedAt: null,
    status: "unknown",
    summary: "Overall report freshness cannot be established until provider adapters are implemented.",
  },
  kind: "report",
  sections: [
    {
      available: false,
      backend: "stub",
      data: {
        profileDefaultsPresent: true,
      },
      errors: [],
      freshness: {
        maxAgeSeconds: null,
        observedAt: null,
        status: "unavailable",
        summary: "No live provider query has run yet for this section.",
      },
      id: "railway",
      source: "lp-obs-contract",
      status: "unavailable",
      summary:
        "railway provider adapter is not implemented yet; the contract surface is locked for WP-02+ work.",
      title: "Railway section",
      warnings: [
        {
          code: "PROVIDER_NOT_IMPLEMENTED",
          summary: "railway adapter is intentionally stubbed during WP-01",
        },
      ],
    },
  ],
  summary: "Report orchestration contract is locked; provider sections are present but not implemented yet.",
  warnings: [
    {
      code: "REPORT_STUB_ONLY",
      summary: "report infra currently returns contract-level stub sections until provider adapters land",
    },
  ],
};

const UNAVAILABLE_FIXTURE = {
  available: false,
  backend: "stub",
  data: {
    profileDefaultsPresent: true,
  },
  errors: [],
  freshness: {
    maxAgeSeconds: null,
    observedAt: null,
    status: "unavailable",
    summary: "No live provider query has run yet for this section.",
  },
  id: "cloudflare",
  source: "lp-obs-contract",
  status: "unavailable",
  summary:
    "cloudflare provider adapter is not implemented yet; the contract surface is locked for WP-02+ work.",
  title: "Cloudflare section",
  warnings: [
    {
      code: "PROVIDER_NOT_IMPLEMENTED",
      summary: "cloudflare adapter is intentionally stubbed during WP-01",
    },
  ],
};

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
    expect(() => assertCommandResult(DOCTOR_FIXTURE)).not.toThrow();
    expect(() => assertCommandResult(REPORT_FIXTURE)).not.toThrow();
    expect(DOCTOR_FIXTURE).toMatchSnapshot("doctor-contract-success");
    expect(REPORT_FIXTURE).toMatchSnapshot("report-infra-partial");
    expect(UNAVAILABLE_FIXTURE).toMatchSnapshot("section-unavailable");
  });

  test("usage errors map to exit code 30", async () => {
    const execution = await executeCli(["report", "infra"], new Date("2026-03-12T12:00:00.000Z"));
    expect(execution.exitCode).toBe(30);
    expect(execution.result.exit.classification).toBe("usageOrConfig");
  });

  test("workflow-log target flags are mutually exclusive", async () => {
    const execution = await executeCli(
      [
        "postgres",
        "workflow-log",
        "--poster-id",
        "poster-1",
        "--lineage-id",
        "lineage-1",
      ],
      new Date("2026-03-12T12:00:00.000Z"),
    );

    expect(execution.exitCode).toBe(30);
    expect(execution.result.summary).toContain("mutually exclusive");
  });
});
