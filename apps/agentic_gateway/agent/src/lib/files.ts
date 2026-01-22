import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { dirname, join } from 'node:path';

export async function ensureDir(path: string): Promise<void> {
  await mkdir(path, { recursive: true });
}

export async function writeJson(path: string, data: any): Promise<void> {
  await ensureDir(dirname(path));
  await writeFile(path, JSON.stringify(data, null, 2), 'utf8');
}

export async function readJson(path: string): Promise<any> {
  const txt = await readFile(path, 'utf8');
  return JSON.parse(txt);
}

export function p(...parts: string[]): string {
  return join(...parts);
}
