import { describe, expect, it } from "bun:test";

describe("lp help", () => {
  it("does not advertise MCP surfaces", () => {
    const cwd = new URL("..", import.meta.url).pathname;
    const result = Bun.spawnSync({
      cmd: ["bun", "run", "src/index.ts", "--help"],
      cwd,
      stdout: "pipe",
      stderr: "pipe",
    });

    expect(result.exitCode).toBe(0);
    const output = new TextDecoder().decode(result.stdout);
    expect(output).toContain("lp - Local Pulse CLI");
    expect(output).not.toContain("mcp add");
    expect(output).not.toContain("--mcp");
  });
});
