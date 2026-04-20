import { afterEach, beforeEach, describe, expect, test } from "bun:test";

import { CliApiError } from "./api-response";
import { classifyError, emitError, type ErrorEnvelope } from "./emit";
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

  test("CliApiError 422 → api_error, exit 1", () => {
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

  test("CliApiError pydantic body flattened into message", () => {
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
    expect(env.kind).toBe("api_error");
    expect(env.message).toContain("Validation failed");
    expect(env.message).toContain("body.title");
  });

  test("TypeError with fetch message → network_error, exit 1", () => {
    const env = classifyError(new TypeError("fetch failed"));
    expect(env.kind).toBe("network_error");
    expect(env.exit_code).toBe(1);
  });

  test("generic Error with 'token' in message → auth_failed, exit 2", () => {
    const env = classifyError(new Error("Invalid token format"));
    expect(env.kind).toBe("auth_failed");
    expect(env.exit_code).toBe(2);
  });

  test("generic Error without 'token' → usage_error, exit 1", () => {
    const env = classifyError(new Error("Unknown command: bogus"));
    expect(env.kind).toBe("usage_error");
    expect(env.exit_code).toBe(1);
    expect(env.message).toBe("Unknown command: bogus");
  });

  test("non-Error value → usage_error with stringified message", () => {
    const env = classifyError("raw string thrown");
    expect(env.kind).toBe("usage_error");
    expect(env.message).toBe("raw string thrown");
  });
});
