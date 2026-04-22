/**
 * Backend-default media caps must track the contract policy so the
 * client-side picker (`services/public-runtime/src/utils/fileValidation.ts`)
 * and the server accept the same ceiling. Before this guard, the
 * backend default was 50MB while the contract (and the UI) advertised
 * 100MB — every file between 50–100MB would pass the UI guard and
 * 413 on the server.
 */

import { afterAll, beforeAll, expect, test } from "bun:test";

import { MAX_VIDEO_BYTES } from "@localpulse/api-contracts";

import {
  getSettings,
  resetSettingsForTesting,
} from "../../src/config/env";

const ORIGINAL_ENV = { ...process.env };

beforeAll(() => {
  process.env = { ...ORIGINAL_ENV };
  delete process.env.MAX_VIDEO_UPLOAD_BYTES;
  process.env.ENVIRONMENT = "test";
  process.env.LOCAL_MODE = "true";
  process.env.OBSERVABILITY_PROVIDER = "noop";
  resetSettingsForTesting();
});

afterAll(() => {
  process.env = { ...ORIGINAL_ENV };
  resetSettingsForTesting();
});

test("default maxVideoUploadBytes matches contract MAX_VIDEO_BYTES", () => {
  expect(getSettings().media.maxVideoUploadBytes).toBe(MAX_VIDEO_BYTES);
});
