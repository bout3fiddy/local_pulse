import { mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

import { describe, expect, it } from 'bun:test';

import { loadRootEnv } from './env.js';

async function withTempDir(fn: (dir: string) => Promise<void>): Promise<void> {
  const dir = await mkdtemp(join(tmpdir(), 'agent-env-'));
  try {
    await fn(dir);
  } finally {
    await rm(dir, { recursive: true, force: true });
  }
}

describe('loadRootEnv', () => {
  it('loads values from .env without overriding existing variables', async () => {
    const originalAdmin = process.env.ADMIN_EMAIL;
    const originalRegion = process.env.DEFAULT_REGION;
    try {
      process.env.ADMIN_EMAIL = 'existing@example.com';
      delete process.env.DEFAULT_REGION;
      delete process.env.QUOTED_VALUE;
      delete process.env.EXPORT_VALUE;
      delete process.env.EXPORTED_KEY;

      await withTempDir(async (dir) => {
        await writeFile(
          join(dir, '.env'),
          [
            'ADMIN_EMAIL=from_file@example.com',
            'DEFAULT_REGION=NL',
            'QUOTED_VALUE="hello world"',
            'EXPORT_VALUE=exported # with comment',
            'export EXPORTED_KEY=ok'
          ].join('\n'),
          'utf8'
        );

        await loadRootEnv(dir);
      });

      expect(process.env.ADMIN_EMAIL).toBe('existing@example.com');
      expect(process.env.DEFAULT_REGION).toBe('NL');
      expect(process.env.QUOTED_VALUE).toBe('hello world');
      expect(process.env.EXPORT_VALUE).toBe('exported');
      expect(process.env.EXPORTED_KEY).toBe('ok');
    } finally {
      if (originalAdmin === undefined) {
        delete process.env.ADMIN_EMAIL;
      } else {
        process.env.ADMIN_EMAIL = originalAdmin;
      }
      if (originalRegion === undefined) {
        delete process.env.DEFAULT_REGION;
      } else {
        process.env.DEFAULT_REGION = originalRegion;
      }
      delete process.env.QUOTED_VALUE;
      delete process.env.EXPORT_VALUE;
      delete process.env.EXPORTED_KEY;
    }
  });
});
