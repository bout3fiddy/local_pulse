export interface CommandRunnerOptions {
  command: string[];
  cwd?: string;
  env?: Record<string, string | undefined>;
  timeoutMs: number;
  killGraceMs?: number;
}

export interface CommandRunResult {
  command: string[];
  stdout: string;
  stderr: string;
  exitCode: number | null;
  timedOut: boolean;
  durationMs: number;
}

export interface CommandRunner {
  run(options: CommandRunnerOptions): Promise<CommandRunResult>;
}

async function readStream(stream: unknown): Promise<string> {
  if (!stream) {
    return "";
  }

  return new Response(stream as BodyInit).text();
}

export const bunCommandRunner: CommandRunner = {
  async run(options: CommandRunnerOptions): Promise<CommandRunResult> {
    const startedAt = Date.now();
    const killGraceMs = options.killGraceMs ?? 5_000;
    const processRef = Bun.spawn(options.command, {
      cwd: options.cwd,
      env: {
        ...process.env,
        ...options.env,
      },
      stdin: "ignore",
      stdout: "pipe",
      stderr: "pipe",
    });

    let timedOut = false;
    let forcedKillTimeout: ReturnType<typeof setTimeout> | undefined;
    const timeout = setTimeout(() => {
      timedOut = true;
      try {
        processRef.kill("SIGTERM");
      } catch {}

      forcedKillTimeout = setTimeout(() => {
        try {
          processRef.kill("SIGKILL");
        } catch {}
      }, killGraceMs);
    }, options.timeoutMs);

    try {
      const [exitCode, stdout, stderr] = await Promise.all([
        processRef.exited,
        readStream(processRef.stdout),
        readStream(processRef.stderr),
      ]);

      return {
        command: options.command,
        stdout,
        stderr,
        exitCode,
        timedOut,
        durationMs: Date.now() - startedAt,
      };
    } finally {
      clearTimeout(timeout);
      if (forcedKillTimeout) {
        clearTimeout(forcedKillTimeout);
      }
    }
  },
};
