import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

export function repoRoot(): string {
  if (process.env.REPO_ROOT && process.env.REPO_ROOT.trim().length > 0) {
    return process.env.REPO_ROOT.trim();
  }
  return resolve(fileURLToPath(new URL('../../../../../', import.meta.url)));
}
