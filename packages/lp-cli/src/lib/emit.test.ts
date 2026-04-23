import { afterEach, beforeEach, describe, expect, test } from "bun:test";

import { CliApiError } from "./api-response";
import {
  AuthFormatError,
  classifyError,
  DevicePairingError,
  emitError,
  emitProgress,
  emitSchemaInvalid,
  emitWarning,
  type ErrorEnvelope,
} from "./emit";
import { setJsonOutput } from "./output-mode";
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
  const envelope: ErrorEnvelope = {
    ok: false,
    kind: "usage_error",
    message: "something went wrong",
    remedy: "Run `localpulse --help` for usage.",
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

  test("human mode: stderr gets 'Error: <message>', stdout empty", () => {
    const stdout = new StreamCollector();
    const stderr = new StreamCollector();
    emitError(envelope, { jsonOutput: false, stdout: stdout.asStream(), stderr: stderr.asStream() });

    expect(stdout.text()).toBe("");
    expect(stderr.text()).toBe("Error: something went wrong\n");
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

describe("classifyError", () => {
  test("CliApiError 401 → auth_failed, exit 2", () => {
    const env = classifyError(new CliApiError("Unauthorized", { httpStatus: 401 }));
    expect(env.kind).toBe("auth_failed");
    expect(env.exit_code).toBe(2);
    expect(env.http_status).toBe(401);
  });

  test("CliApiError 403 → auth_failed, exit 2", () => {
    const env = classifyError(new CliApiError("Forbidden", { httpStatus: 403 }));
    expect(env.kind).toBe("auth_failed");
    expect(env.exit_code).toBe(2);
  });

  test("CliApiError 404 → not_found, exit 6", () => {
    const env = classifyError(new CliApiError("Not Found", { httpStatus: 404 }));
    expect(env.kind).toBe("not_found");
    expect(env.exit_code).toBe(6);
    expect(env.http_status).toBe(404);
  });

  test("CliApiError bare 422 without validation_issues → api_error, exit 1", () => {
    const env = classifyError(new CliApiError("Unprocessable", { httpStatus: 422 }));
    expect(env.kind).toBe("api_error");
    expect(env.exit_code).toBe(1);
    expect(env.http_status).toBe(422);
  });

  test("CliApiError 500 → api_error, exit 3", () => {
    const env = classifyError(new CliApiError("Internal", { httpStatus: 500 }));
    expect(env.kind).toBe("api_error");
    expect(env.exit_code).toBe(3);
    expect(env.remedy).toMatch(/transient/i);
  });

  test("CliApiError 502 → api_error, exit 3", () => {
    const env = classifyError(new CliApiError("Bad Gateway", { httpStatus: 502 }));
    expect(env.kind).toBe("api_error");
    expect(env.exit_code).toBe(3);
  });

  test("CliApiError legacy pydantic body flattened into message", () => {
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
    // No structured `validation_issues` → falls through to api_error
    // and `extractApiErrorMessage` flattens the legacy shape into message.
    expect(env.kind).toBe("api_error");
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
    expect(env.kind).toBe("schema_invalid");
    expect(env.stage).toBe("server");
    expect(env.exit_code).toBe(1);
    expect(env.http_status).toBe(422);
    expect(env.message).toBe("Validation failed");
    const findings = env.findings as Array<{ field: string; message: string; action?: string }>;
    expect(findings).toHaveLength(2);
    expect(findings[0]!.field).toBe("description_paragraphs[0]");
    expect(findings[0]!.action).toContain("paragraphs");
    expect(findings[1]!.field).toBe("embed_urls[0].url");
    expect(findings[1]!.action).toContain("embeds");
  });

  test("CliApiError 422 with empty validation_issues falls through to api_error", () => {
    const env = classifyError(
      new CliApiError("Unprocessable", {
        httpStatus: 422,
        body: { detail: "Validation failed", validation_issues: [] },
      }),
    );
    expect(env.kind).toBe("api_error");
  });

  test("TypeError with fetch message → network_error, exit 1", () => {
    const env = classifyError(new TypeError("fetch failed"));
    expect(env.kind).toBe("network_error");
    expect(env.exit_code).toBe(1);
    expect(env.remedy).toContain("localpulse config");
  });

  test("Bun connection-refused error (plain Error + code) → network_error", () => {
    // Regression: Bun's `fetch` to an unreachable target throws a plain
    // `Error` with `code="ConnectionRefused"` and a user-hostile message
    // ("Unable to connect. Is the computer able to access the url?").
    // The pre-0.10.0 narrow `instanceof TypeError` check missed it and
    // misclassified as `usage_error`.
    const bunErr = Object.assign(
      new Error("Unable to connect. Is the computer able to access the url?"),
      { code: "ConnectionRefused" },
    );
    const env = classifyError(bunErr);
    expect(env.kind).toBe("network_error");
    expect(env.remedy).toContain("localpulse config");
  });

  test("DNS failure (ENOTFOUND / EAI_AGAIN) → network_error", () => {
    const dnsErr = Object.assign(new Error("getaddrinfo ENOTFOUND nope.example"), {
      code: "ENOTFOUND",
    });
    expect(classifyError(dnsErr).kind).toBe("network_error");
    const eaiErr = Object.assign(new Error("EAI_AGAIN"), { code: "EAI_AGAIN" });
    expect(classifyError(eaiErr).kind).toBe("network_error");
  });

  test("AuthFormatError → auth_failed with --device remedy, exit 2", () => {
    const env = classifyError(
      new AuthFormatError("Invalid token format. Expected lp_cli_<uuid>_<secret>."),
    );
    expect(env.kind).toBe("auth_failed");
    expect(env.exit_code).toBe(2);
    expect(env.remedy).toContain("auth login --device");
  });

  test("DevicePairingError → auth_failed with pairing-aware remedy", () => {
    const env = classifyError(
      new DevicePairingError(
        "Maximum active CLI tokens reached for this user (limit 5).",
        409,
      ),
    );
    expect(env.kind).toBe("auth_failed");
    expect(env.exit_code).toBe(2);
    expect(env.http_status).toBe(409);
    expect(env.source).toBe("device_pairing");
    expect(env.remedy).toContain("Maximum active CLI tokens");
    expect(env.remedy).toContain("auth login --device");
  });

  test("DevicePairingError 5xx → api_error with retry remedy (not re-auth)", () => {
    // Regression: 500/503 on `/api/auth/device/token` used to map to
    // `auth_failed`, sending agents into the re-auth/revoke path for a
    // transient infrastructure failure. 5xx during pairing must stay
    // retriable so agents wait-and-retry.
    const env500 = classifyError(
      new DevicePairingError("Internal server error", 500),
    );
    expect(env500.kind).toBe("api_error");
    expect(env500.exit_code).toBe(3);
    expect(env500.http_status).toBe(500);
    expect(env500.source).toBe("device_pairing");
    expect(env500.remedy).toMatch(/transient/i);
    expect(env500.remedy).not.toContain("auth login");

    const env503 = classifyError(
      new DevicePairingError("Service Unavailable", 503),
    );
    expect(env503.kind).toBe("api_error");
    expect(env503.exit_code).toBe(3);
    expect(env503.http_status).toBe(503);
  });

  test("CliApiError 422 with body-prefixed loc → schema_invalid findings carry actions", () => {
    // Regression: backend validation middleware always prepends `body` /
    // `query` / `path` to `loc` (see `zodIssuesToValidationDetail`).
    // `annotateFindings`' anchored patterns don't see through that
    // prefix, so server-side findings used to lose the
    // `drafts guide --section` action hints. Strip the prefix before
    // formatting so server findings match client-side `drafts lint`.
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
    expect(env.kind).toBe("schema_invalid");
    const findings = env.findings as Array<{ field: string; message: string; action?: string }>;
    expect(findings).toHaveLength(3);
    expect(findings[0]!.field).toBe("description_paragraphs[0]");
    expect(findings[0]!.action).toContain("paragraphs");
    expect(findings[1]!.field).toBe("embed_urls[0].url");
    expect(findings[1]!.action).toContain("embeds");
    // `query.limit` has no matching charter section — field still
    // strips the prefix but no action is attached.
    expect(findings[2]!.field).toBe("limit");
    expect(findings[2]!.action).toBeUndefined();
  });

  test("401/403 remedies point at auth login --device", () => {
    const env401 = classifyError(new CliApiError("Unauthorized", { httpStatus: 401 }));
    expect(env401.remedy).toContain("auth login --device");
    const env403 = classifyError(new CliApiError("Forbidden", { httpStatus: 403 }));
    expect(env403.remedy).toContain("auth login --device");
  });

  test("generic Error with 'token' in message → usage_error (only AuthFormatError promotes)", () => {
    const env = classifyError(new Error("Invalid token format"));
    expect(env.kind).toBe("usage_error");
    expect(env.exit_code).toBe(1);
    expect(env.remedy).toContain("--help");
  });

  test("generic Error → usage_error with remedy pointing at --help", () => {
    const env = classifyError(new Error("Unknown command: bogus"));
    expect(env.kind).toBe("usage_error");
    expect(env.exit_code).toBe(1);
    expect(env.message).toBe("Unknown command: bogus");
    expect(env.remedy).toContain("--help");
  });

  test("non-Error value → usage_error with stringified message", () => {
    const env = classifyError("raw string thrown");
    expect(env.kind).toBe("usage_error");
    expect(env.message).toBe("raw string thrown");
  });
});

describe("emitSchemaInvalid", () => {
  test("always emits stage:\"schema\" — no caller needs to set it", () => {
    // Regression (Bugbot on PR #137): AGENTS.md documents
    // `schema_invalid` envelopes carry `stage: "schema" | "read" | "server"`,
    // but the client-side path used to only set `stage` when callers
    // passed it in `extra`. `runCreateAndUpload` forgot to, so `drafts
    // create` / `publish` emitted `stage: undefined` — silently breaking
    // agents that branch on the field.
    const stdout = new StreamCollector();
    emitSchemaInvalid({
      file: "/tmp/does-not-matter.json",
      findings: [{ field: "title", message: "Field required" }],
      jsonOutput: true,
      stdout: stdout.asStream(),
    });
    const env = JSON.parse(stdout.text().trimEnd()) as Record<string, unknown>;
    expect(env.kind).toBe("schema_invalid");
    expect(env.stage).toBe("schema");
  });

  test("callers passing `extra` cannot accidentally override stage", () => {
    // The hardcoded `stage: "schema"` must land after the `...extra`
    // spread so it wins — emitSchemaInvalid is always a client-side
    // path by construction.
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
