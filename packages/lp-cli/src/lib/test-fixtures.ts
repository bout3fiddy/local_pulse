import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

export class StreamCollector {
  readonly chunks: string[] = [];
  write = (chunk: unknown): boolean => {
    this.chunks.push(String(chunk));
    return true;
  };
  text(): string {
    return this.chunks.join("");
  }
  asStream(): NodeJS.WritableStream {
    return this as unknown as NodeJS.WritableStream;
  }
}

export class ExitCalled extends Error {
  constructor(readonly code: number) {
    super(`exit(${code})`);
    this.name = "ExitCalled";
  }
}

export const throwOnExit = ((code: number) => {
  throw new ExitCalled(code);
}) as (code: number) => never;

export type TempXdgHome = {
  path: string;
  cleanup(): Promise<void>;
};

export async function setupTempXdgHome(prefix: string): Promise<TempXdgHome> {
  const path = await mkdtemp(join(tmpdir(), prefix));
  process.env.XDG_CONFIG_HOME = path;
  return {
    path,
    async cleanup() {
      await rm(path, { recursive: true, force: true });
    },
  };
}

export function captureStderr(): { chunks: string[]; restore: () => void } {
  const chunks: string[] = [];
  const original = process.stderr.write.bind(process.stderr);
  process.stderr.write = ((chunk: unknown) => {
    chunks.push(String(chunk));
    return true;
  }) as typeof process.stderr.write;
  return { chunks, restore: () => void (process.stderr.write = original) };
}

export function captureStdout(): { chunks: string[]; restore: () => void } {
  const chunks: string[] = [];
  const original = process.stdout.write.bind(process.stdout);
  process.stdout.write = ((chunk: unknown) => {
    chunks.push(String(chunk));
    return true;
  }) as typeof process.stdout.write;
  return { chunks, restore: () => void (process.stdout.write = original) };
}
