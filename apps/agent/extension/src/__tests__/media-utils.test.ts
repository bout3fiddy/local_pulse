import { test, expect } from 'bun:test';

import { looksLikeVideoBytes } from '../media-utils';

test('looksLikeVideoBytes detects mp4 signature', () => {
  const header = new Uint8Array([0x00, 0x00, 0x00, 0x18, 0x66, 0x74, 0x79, 0x70]);
  expect(looksLikeVideoBytes(header.buffer)).toBe(true);
});

test('looksLikeVideoBytes detects webm signature', () => {
  const header = new Uint8Array([0x1a, 0x45, 0xdf, 0xa3, 0x00, 0x00, 0x00, 0x00]);
  expect(looksLikeVideoBytes(header.buffer)).toBe(true);
});

test('looksLikeVideoBytes rejects non-video bytes', () => {
  const header = new Uint8Array([0x00, 0x01, 0x02, 0x03]);
  expect(looksLikeVideoBytes(header.buffer)).toBe(false);
});
