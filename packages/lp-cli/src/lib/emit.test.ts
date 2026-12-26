import { describe, expect, it } from "bun:test";

import { classifyError, emitError, emitWarning } from "./emit";
import { CliApiError } from "./wire/api-response";

describe("classifyError", () => {
  it("maps 404 with event_not_found to exit 6", () => {
    const err = new CliApiError("Not found", {
      httpStatus: 404,
      body: { detail: "Event not found", code: "event_not_found" },
    });
    const env = classifyError(err);
    expect(env.status).toBe("failure");
    expect(env.code).toBe("not_found");
    expect(env.exit_code).toBe(6);
  });

  it("maps 5xx to server_error_5xx with exit 3", () => {
    const err = new CliApiError("DB down", { httpStatus: 503 });
    const env = classifyError(err);
    expect(env.code).toBe("server_error_5xx");
    expect(env.exit_code).toBe(3);
  });

  it("maps fetch TypeError to network_unreachable", () => {
    const env = classifyError(new TypeError("fetch failed"));
    expect(env.code).toBe("network_unreachable");
    expect(env.exit_code).toBe(1);
  });

  it("maps generic Error to usage_error", () => {
    const env = classifyError(new Error("bad arg"));
    expect(env.code).toBe("usage_error");
    expect(env.exit_code).toBe(1);
  });
});

describe("emitError & emitWarning", () => {
  it("writes failure JSON to stdout when jsonOutput is true", () => {
    let out = "";
    let err = "";
    const fakeStdout = { write: (s: string) => { out += s; return true; } } as unknown as NodeJS.WritableStream;
    const fakeStderr = { write: (s: string) => { err += s; return true; } } as unknown as NodeJS.WritableStream;

    emitError(classifyError(new Error("oops")), {
      jsonOutput: true,
      stdout: fakeStdout,
      stderr: fakeStderr,
    });
    expect(JSON.parse(out).code).toBe("usage_error");
    expect(err).toBe("");
    process.exitCode = 0;
  });

  it("writes warning event to stderr", () => {
    let err = "";
    const fakeStderr = { write: (s: string) => { err += s; return true; } } as unknown as NodeJS.WritableStream;
    emitWarning("flag_conflict", { winning: "json" }, { jsonOutput: true, stderr: fakeStderr });
    expect(JSON.parse(err)).toEqual({ event: "warning.flag_conflict", winning: "json" });
  });
});
