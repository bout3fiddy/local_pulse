import { spawn } from 'node:child_process';

export type ExecJsonOptions = {
  cwd?: string;
  env?: Record<string, string | undefined>;
  timeoutMs?: number;
};

export async function execJson(cmd: string[], opts: ExecJsonOptions = {}): Promise<any> {
  const [bin, ...args] = cmd;
  return new Promise((resolve, reject) => {
    const child = spawn(bin, args, {
      cwd: opts.cwd,
      env: { ...process.env, ...opts.env },
      stdio: ['ignore', 'pipe', 'pipe'],
    });

    let stdout = '';
    let stderr = '';

    const timeout = opts.timeoutMs
      ? setTimeout(() => {
          child.kill('SIGKILL');
          reject(new Error(`execJson timeout after ${opts.timeoutMs}ms: ${cmd.join(' ')}`));
        }, opts.timeoutMs)
      : null;

    child.stdout.on('data', (d) => (stdout += d.toString('utf8')));
    child.stderr.on('data', (d) => (stderr += d.toString('utf8')));

    child.on('error', (err) => {
      if (timeout) clearTimeout(timeout);
      reject(err);
    });

    child.on('close', (code) => {
      if (timeout) clearTimeout(timeout);
      const trimmed = stdout.trim();
      if (code !== 0) {
        return reject(
          new Error(
            `execJson failed (code=${code}).\ncmd: ${cmd.join(' ')}\nstdout: ${trimmed}\nstderr: ${stderr.trim()}`
          )
        );
      }
      try {
        resolve(trimmed ? JSON.parse(trimmed) : {});
      } catch (e: any) {
        reject(
          new Error(
            `execJson JSON parse error: ${e?.message ?? e}\ncmd: ${cmd.join(' ')}\nstdout: ${trimmed}\nstderr: ${stderr.trim()}`
          )
        );
      }
    });
  });
}

export async function execText(cmd: string[], opts: ExecJsonOptions = {}): Promise<string> {
  const [bin, ...args] = cmd;
  return new Promise((resolve, reject) => {
    const child = spawn(bin, args, {
      cwd: opts.cwd,
      env: { ...process.env, ...opts.env },
      stdio: ['ignore', 'pipe', 'pipe'],
    });

    let stdout = '';
    let stderr = '';

    const timeout = opts.timeoutMs
      ? setTimeout(() => {
          child.kill('SIGKILL');
          reject(new Error(`execText timeout after ${opts.timeoutMs}ms: ${cmd.join(' ')}`));
        }, opts.timeoutMs)
      : null;

    child.stdout.on('data', (d) => (stdout += d.toString('utf8')));
    child.stderr.on('data', (d) => (stderr += d.toString('utf8')));

    child.on('error', (err) => {
      if (timeout) clearTimeout(timeout);
      reject(err);
    });

    child.on('close', (code) => {
      if (timeout) clearTimeout(timeout);
      if (code !== 0) {
        return reject(
          new Error(`execText failed (code=${code}).\ncmd: ${cmd.join(' ')}\nstderr: ${stderr.trim()}`)
        );
      }
      resolve(stdout);
    });
  });
}
