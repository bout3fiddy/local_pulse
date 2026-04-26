import { afterEach, beforeEach, describe, expect, test } from "bun:test";

import { CliApiError } from "./wire/api-response";
import {
  AuthFormatError,
  classifyError,
  DevicePairingError,
  emitError,
  emitProgress,
  emitSchemaInvalid,
  emitWarning,
  type FailureEnvelope,
} from "./emit";
import { setJsonOutput } from "./runtime/output-mode";
import { StreamCollector } from "./test-fixtures";

let previousExitCode: number | undefined;

beforeEach(() => {
  previousExitCode = process.exitCode;
  process.exitCode = 0;
});

afterEach(() => {
  process.exitCode = previousExitCode;
});

describe("emitError", () => {
  const envelope: FailureEnvelope = {
    status: "failure",
    code: "usage_error",
    message: "something went wrong",
    next_action: { action: "ask_human", reason: "usage" },
    exit_code: 7,
  };

  test("json mode: stdout gets the envelope as one newline-terminated line, stderr empty", () => {
    const stdout = new StreamCollector();
    const stderr = new StreamCollector();
    emitError(envelope, { jsonOutput: true, stdout: stdout.asStream(), stderr: stderr.asStream() });

    expect(stderr.text()).toBe("");
    const lines = stdout.text().split("\n");
    expect(lines).toHaveLength(2);
    expect(lines[1]).toBe("");
    expect(JSON.parse(lines[0]!)).toEqual(envelope);
    expect(process.exitCode).toBe(7);
  });

  test("human mode: stderr gets message + rendered next_action prose, stdout empty", () => {
    const stdout = new StreamCollector();
    const stderr = new StreamCollector();
    emitError(envelope, { jsonOutput: false, stdout: stdout.asStream(), stderr: stderr.asStream() });

    expect(stdout.text()).toBe("");
    const out = stderr.text();
    expect(out).toContain("Error: something went wrong");
    expect(out).toContain("Usage error"); // ask_human(usage) → usage hint
    expect(process.exitCode).toBe(7);
  });

  test("human mode: humanText overrides the default format", () => {
    const stderr = new StreamCollector();
    emitError(envelope, {
      jsonOutput: false,
      humanText: "Custom block:\n  line 1\n  line 2\n",
      stderr: stderr.asStream(),
    });

    expect(stderr.text()).toBe("Custom block:\n  line 1\n  line 2\n");
    expect(process.exitCode).toBe(7);
  });
});

describe("FAILURE_CODES vocabulary", () => {
  test("includes the WP-01 poster_slop code", async () => {
    const { FAILURE_CODES } = await import("./emit/types");
    expect(FAILURE_CODES).toContain("poster_slop");
  });

  test("emitError accepts a poster_slop envelope and forwards the next_action", () => {
    const stdout = new StreamCollector();
    const envelope: FailureEnvelope = {
      status: "failure",
      code: "poster_slop",
      message: "Poster rejected: 2 findings.",
      next_action: {
        action: "fix_poster",
        reason: "too_small",
        floor: { bytes: 20480 },
      },
      exit_code: 1,
      file: "tiny.jpg",
      findings: [
        { field: "poster", vector: "file_size_floor", message: "x", action: "y" },
      ],
    };
    emitError(envelope, { jsonOutput: true, stdout: stdout.asStream() });
    const parsed = JSON.parse(stdout.text().trimEnd()) as Record<string, unknown>;
    expect(parsed.code).toBe("poster_slop");
    expect(parsed.next_action).toEqual({
      action: "fix_poster",
      reason: "too_small",
      floor: { bytes: 20480 },
    });
  });
});

describe("classifyError", () => {
  test("CliApiError 401 → auth_token_invalid, exit 2", () => {
    const env = classifyError(new CliApiError("Unauthorized", { httpStatus: 401 }));
    expect(env.status).toBe("failure");
    expect(env.code).toBe("auth_token_invalid");
    expect(env.exit_code).toBe(2);
    expect(env.http_status).toBe(401);
    expect(env.next_action.action).toBe("fix_auth");
  });

  test("CliApiError 403 → auth_token_invalid, exit 2", () => {
    const env = classifyError(new CliApiError("Forbidden", { httpStatus: 403 }));
    expect(env.code).toBe("auth_token_invalid");
    expect(env.exit_code).toBe(2);
  });

  test("CliApiError 404 → not_found, exit 6", () => {
    const env = classifyError(new CliApiError("Not Found", { httpStatus: 404 }));
    expect(env.code).toBe("not_found");
    expect(env.exit_code).toBe(6);
    expect(env.http_status).toBe(404);
    expect(env.next_action).toEqual({ action: "ask_human", reason: "id_unknown" });
  });

  test("CliApiError bare 422 without validation_issues → validation_error_422, exit 1", () => {
    const env = classifyError(new CliApiError("Unprocessable", { httpStatus: 422 }));
    expect(env.code).toBe("validation_error_422");
    expect(env.exit_code).toBe(1);
    expect(env.http_status).toBe(422);
    expect(env.next_action.action).toBe("fix_input");
  });

  test("CliApiError 500 → server_error_5xx, exit 3", () => {
    const env = classifyError(new CliApiError("Internal", { httpStatus: 500 }));
    expect(env.code).toBe("server_error_5xx");
    expect(env.exit_code).toBe(3);
    expect(env.next_action).toEqual({ action: "retry", retry_after_seconds: 30 });
  });

  test("CliApiError 502 → server_error_5xx, exit 3", () => {
    const env = classifyError(new CliApiError("Bad Gateway", { httpStatus: 502 }));
    expect(env.code).toBe("server_error_5xx");
    expect(env.exit_code).toBe(3);
  });

  test("CliApiError 429 → rate_limited_429, exit 1", () => {
    const env = classifyError(
      new CliApiError("Too Many Requests", {
        httpStatus: 429,
        body: { retry_after: 42 },
      }),
    );
    expect(env.code).toBe("rate_limited_429");
    expect(env.exit_code).toBe(1);
    expect(env.next_action).toEqual({ action: "retry", retry_after_seconds: 42 });
  });

  test("CliApiError legacy pydantic body → validation_error_422", () => {
    const env = classifyError(
      new CliApiError("Unprocessable", {
        httpStatus: 422,
        body: {
          detail: {
            message: "Validation failed",
            details: {
              errors: [
                { loc: ["body", "title"], type: "missing", msg: "Field required" },
              ],
            },
          },
        },
      }),
    );
    // No structured `validation_issues` → bare-422 handler (validation_error_422).
    expect(env.code).toBe("validation_error_422");
    expect(env.message).toContain("Validation failed");
    expect(env.message).toContain("body.title");
  });

  test("CliApiError 422 with validation_issues → schema_invalid with structured findings", () => {
    const env = classifyError(
      new CliApiError("Unprocessable", {
        httpStatus: 422,
        body: {
          detail: "Validation failed",
          validation_issues: [
            { loc: ["description_paragraphs", 0], msg: "too many sentences", type: "custom" },
            { loc: ["embed_urls", 0, "url"], msg: "invalid spotify URL", type: "regex" },
          ],
        },
      }),
    );
    expect(env.code).toBe("schema_invalid");
    expect(env.stage).toBe("server");
    expect(env.exit_code).toBe(1);
    expect(env.http_status).toBe(422);
    expect(env.message).toBe("Validation failed");
    expect(env.next_action.action).toBe("fix_input");
    expect(env.next_action.target_field).toBe("description_paragraphs[0]");
    expect(env.next_action.charter_section).toBe("paragraphs");
    const findings = env.findings as Array<{
      field: string;
      message: string;
      action?: string;
      next_action: { action: string; target_field: string; charter_section?: string };
    }>;
    expect(findings).toHaveLength(2);
    expect(findings[0]!.field).toBe("description_paragraphs[0]");
    expect(findings[0]!.action).toContain("paragraphs");
    expect(findings[0]!.next_action).toEqual({
      action: "fix_input",
      target_field: "description_paragraphs[0]",
      charter_section: "paragraphs",
    });
    expect(findings[1]!.field).toBe("embed_urls[0].url");
    expect(findings[1]!.next_action.charter_section).toBe("embeds");
  });

  test("CliApiError 422 with empty validation_issues falls through to validation_error_422", () => {
    const env = classifyError(
      new CliApiError("Unprocessable", {
        httpStatus: 422,
        body: { detail: "Validation failed", validation_issues: [] },
      }),
    );
    expect(env.code).toBe("validation_error_422");
  });

  test("TypeError with fetch message → network_unreachable, exit 1", () => {
    const env = classifyError(new TypeError("fetch failed"));
    expect(env.code).toBe("network_unreachable");
    expect(env.exit_code).toBe(1);
    expect(env.next_action).toEqual({ action: "ask_human", reason: "network" });
  });

  test("Bun connection-refused error (plain Error + code) → network_unreachable", () => {
    // Regression: Bun's `fetch` to an unreachable target throws a plain
    // `Error` with `code="ConnectionRefused"` and a user-hostile message.
    // The narrow `instanceof TypeError` check used to miss this.
    const bunErr = Object.assign(
      new Error("Unable to connect. Is the computer able to access the url?"),
      { code: "ConnectionRefused" },
    );
    const env = classifyError(bunErr);
    expect(env.code).toBe("network_unreachable");
  });

  test("DNS failure (ENOTFOUND / EAI_AGAIN) → network_unreachable", () => {
    const dnsErr = Object.assign(new Error("getaddrinfo ENOTFOUND nope.example"), {
      code: "ENOTFOUND",
    });
    expect(classifyError(dnsErr).code).toBe("network_unreachable");
    const eaiErr = Object.assign(new Error("EAI_AGAIN"), { code: "EAI_AGAIN" });
    expect(classifyError(eaiErr).code).toBe("network_unreachable");
  });

  test("AuthFormatError → auth_required with fix_auth, exit 2", () => {
    const env = classifyError(
      new AuthFormatError("Invalid token format. Expected lp_cli_<uuid>_<secret>."),
    );
    expect(env.code).toBe("auth_required");
    expect(env.exit_code).toBe(2);
    expect(env.next_action).toEqual({
      action: "fix_auth",
      command: "auth login --device",
    });
  });

  test("DevicePairingError → auth_device_pairing_failed", () => {
    const env = classifyError(
      new DevicePairingError(
        "Maximum active CLI tokens reached for this user (limit 5).",
        409,
      ),
    );
    expect(env.code).toBe("auth_device_pairing_failed");
    expect(env.exit_code).toBe(2);
    expect(env.http_status).toBe(409);
    expect(env.source).toBe("device_pairing");
    expect(env.next_action).toEqual({
      action: "ask_human",
      reason: "pairing_limit",
    });
  });

  test("DevicePairingError 5xx → server_error_5xx with retry (not re-auth)", () => {
    // Regression: 500/503 on `/api/auth/device/token` used to map to
    // an auth code, sending agents into the re-auth/revoke path for a
    // transient infrastructure failure.
    const env500 = classifyError(
      new DevicePairingError("Internal server error", 500),
    );
    expect(env500.code).toBe("server_error_5xx");
    expect(env500.exit_code).toBe(3);
    expect(env500.http_status).toBe(500);
    expect(env500.next_action.action).toBe("retry");
    expect(env500.next_action.source).toBe("device_pairing");

    const env503 = classifyError(
      new DevicePairingError("Service Unavailable", 503),
    );
    expect(env503.code).toBe("server_error_5xx");
    expect(env503.exit_code).toBe(3);
  });

  test("CliApiError 422 with body-prefixed loc → schema_invalid findings carry next_action", () => {
    // Regression: backend validation middleware always prepends `body` /
    // `query` / `path` to `loc` (see `zodIssuesToValidationDetail`). Strip
    // the prefix so server findings match client-side `drafts lint`.
    const env = classifyError(
      new CliApiError("Unprocessable", {
        httpStatus: 422,
        body: {
          detail: "Validation failed",
          validation_issues: [
            { loc: ["body", "description_paragraphs", 0], msg: "too many sentences", type: "custom" },
            { loc: ["body", "embed_urls", 0, "url"], msg: "invalid spotify URL", type: "regex" },
            { loc: ["query", "limit"], msg: "must be >= 1", type: "too_small" },
          ],
        },
      }),
    );
    expect(env.code).toBe("schema_invalid");
    const findings = env.findings as Array<{
      field: string;
      message: string;
      action?: string;
      next_action: { action: string; target_field: string; charter_section?: string };
    }>;
    expect(findings).toHaveLength(3);
    expect(findings[0]!.field).toBe("description_paragraphs[0]");
    expect(findings[0]!.next_action.charter_section).toBe("paragraphs");
    expect(findings[1]!.field).toBe("embed_urls[0].url");
    expect(findings[1]!.next_action.charter_section).toBe("embeds");
    // `query.limit` has no matching charter section — field strips the
    // prefix but no charter_section is attached.
    expect(findings[2]!.field).toBe("limit");
    expect(findings[2]!.next_action.charter_section).toBeUndefined();
    expect(findings[2]!.next_action.action).toBe("fix_input");
  });

  test("401/403 next_action points at auth login --device", () => {
    const env401 = classifyError(new CliApiError("Unauthorized", { httpStatus: 401 }));
    expect(env401.next_action.command).toBe("auth login --device");
    const env403 = classifyError(new CliApiError("Forbidden", { httpStatus: 403 }));
    expect(env403.next_action.command).toBe("auth login --device");
  });

  test("generic Error with 'token' in message → usage_error (only AuthFormatError promotes)", () => {
    const env = classifyError(new Error("Invalid token format"));
    expect(env.code).toBe("usage_error");
    expect(env.exit_code).toBe(1);
    expect(env.next_action).toEqual({ action: "ask_human", reason: "usage" });
  });

  test("generic Error → usage_error with ask_human next_action", () => {
    const env = classifyError(new Error("Unknown command: bogus"));
    expect(env.code).toBe("usage_error");
    expect(env.exit_code).toBe(1);
    expect(env.message).toBe("Unknown command: bogus");
    expect(env.next_action.action).toBe("ask_human");
  });

  test("non-Error value → usage_error with stringified message", () => {
    const env = classifyError("raw string thrown");
    expect(env.code).toBe("usage_error");
    expect(env.message).toBe("raw string thrown");
  });
});

describe("emitSchemaInvalid", () => {
  test("always emits stage:\"schema\" — no caller needs to set it", () => {
    const stdout = new StreamCollector();
    emitSchemaInvalid({
      file: "/tmp/does-not-matter.json",
      findings: [{ field: "title", message: "Field required" }],
      jsonOutput: true,
      stdout: stdout.asStream(),
    });
    const env = JSON.parse(stdout.text().trimEnd()) as Record<string, unknown>;
    expect(env.status).toBe("failure");
    expect(env.code).toBe("schema_invalid");
    expect(env.stage).toBe("schema");
    expect(env.next_action).toMatchObject({ action: "fix_input", target_field: "title" });
  });

  test("callers passing `extra` cannot accidentally override stage", () => {
    const stdout = new StreamCollector();
    emitSchemaInvalid({
      file: "/tmp/does-not-matter.json",
      findings: [{ field: "title", message: "Field required" }],
      jsonOutput: true,
      extra: { stage: "server", custom_flag: true },
      stdout: stdout.asStream(),
    });
    const env = JSON.parse(stdout.text().trimEnd()) as Record<string, unknown>;
    expect(env.stage).toBe("schema");
    expect(env.custom_flag).toBe(true);
  });

  test("each finding in the payload carries its own next_action", () => {
    const stdout = new StreamCollector();
    emitSchemaInvalid({
      file: "/tmp/does-not-matter.json",
      findings: [
        { field: "description_paragraphs", message: "too short" },
        { field: "tags", message: "not enough" },
      ],
      jsonOutput: true,
      stdout: stdout.asStream(),
    });
    const env = JSON.parse(stdout.text().trimEnd()) as {
      findings: Array<{
        field: string;
        next_action: { action: string; target_field: string; charter_section?: string };
      }>;
    };
    expect(env.findings[0]!.next_action).toEqual({
      action: "fix_input",
      target_field: "description_paragraphs",
      charter_section: "paragraphs",
    });
    expect(env.findings[1]!.next_action).toEqual({
      action: "fix_input",
      target_field: "tags",
      charter_section: "tags",
    });
  });
});

describe("emitProgress / emitWarning", () => {
  afterEach(() => {
    setJsonOutput(false);
  });

  test("emitProgress in JSON mode writes structured JSONL to stderr", () => {
    const stderr = new StreamCollector();
    emitProgress(
      "media_uploading",
      { index: 1, total: 2, path: "foo.jpg" },
      { jsonOutput: true, stderr: stderr.asStream() },
    );
    const parsed = JSON.parse(stderr.text().trimEnd());
    expect(parsed).toEqual({
      event: "media_uploading",
      index: 1,
      total: 2,
      path: "foo.jpg",
    });
    // Progress events never carry status/next_action — they describe
    // non-terminal signals, not outcomes.
    expect(parsed.status).toBeUndefined();
    expect(parsed.next_action).toBeUndefined();
  });

  test("emitProgress in human mode writes humanText to stderr", () => {
    const stderr = new StreamCollector();
    emitProgress(
      "media_uploading",
      { index: 1, total: 2, path: "foo.jpg" },
      { jsonOutput: false, humanText: "Uploading 1/2: foo.jpg\n", stderr: stderr.asStream() },
    );
    expect(stderr.text()).toBe("Uploading 1/2: foo.jpg\n");
  });

  test("emitProgress reads jsonOutput from module-level flag when not passed", () => {
    setJsonOutput(true);
    const stderr = new StreamCollector();
    emitProgress("foo", { bar: 1 }, { stderr: stderr.asStream() });
    const parsed = JSON.parse(stderr.text().trimEnd());
    expect(parsed.event).toBe("foo");
  });

  test("emitWarning prefixes event name with `warning.`", () => {
    const stderr = new StreamCollector();
    emitWarning(
      "config_corrupted",
      { path: "/x/y" },
      { jsonOutput: true, stderr: stderr.asStream() },
    );
    const parsed = JSON.parse(stderr.text().trimEnd());
    expect(parsed).toEqual({
      event: "warning.config_corrupted",
      path: "/x/y",
    });
  });
});
