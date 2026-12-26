import { describe, expect, it } from "bun:test";

import { reportEventNotFound } from "./not-found";

describe("reportEventNotFound", () => {
  it("emits not_found JSON envelope and sets exit 6", () => {
    let out = "";
    let err = "";
    const fakeStdout = { write: (s: string) => { out += s; return true; } } as unknown as NodeJS.WritableStream;
    const fakeStderr = { write: (s: string) => { err += s; return true; } } as unknown as NodeJS.WritableStream;

    reportEventNotFound("abc-123", {
      jsonOutput: true,
      stdout: fakeStdout,
      stderr: fakeStderr,
    });

    expect(process.exitCode).toBe(6);
    expect(err).toBe("");
    const parsed = JSON.parse(out);
    expect(parsed).toMatchObject({
      status: "failure",
      code: "not_found",
      poster_id: "abc-123",
      exit_code: 6,
    });
    process.exitCode = 0;
  });
});
