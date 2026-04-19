/**
 * Unit tests for `services/drafts/media-limits.ts`.
 */

import { describe, expect, test } from "bun:test";

import {
  checkDraftMediaLimits,
  DraftMediaLimitError,
} from "../../../src/services/drafts/media-limits";

describe("checkDraftMediaLimits", () => {
  test("allows one more when counts are under cap", () => {
    expect(() =>
      checkDraftMediaLimits({
        totalCount: 1,
        videoCount: 0,
        mediaType: "image",
        maxTotal: 3,
        maxVideo: 1,
      }),
    ).not.toThrow();
  });

  test("rejects when total count would exceed cap", () => {
    expect(() =>
      checkDraftMediaLimits({
        totalCount: 3,
        videoCount: 0,
        mediaType: "image",
        maxTotal: 3,
        maxVideo: 1,
      }),
    ).toThrow(DraftMediaLimitError);
  });

  test("rejects videos once the per-type cap is hit (even if total is under cap)", () => {
    expect(() =>
      checkDraftMediaLimits({
        totalCount: 1,
        videoCount: 1,
        mediaType: "video",
        maxTotal: 3,
        maxVideo: 1,
      }),
    ).toThrow(DraftMediaLimitError);
  });

  test("image uploads do not trigger the video-cap branch", () => {
    expect(() =>
      checkDraftMediaLimits({
        totalCount: 2,
        videoCount: 1,
        mediaType: "image",
        maxTotal: 3,
        maxVideo: 1,
      }),
    ).not.toThrow();
  });

  test("error messages mirror the Python surface", () => {
    const total = (): void =>
      checkDraftMediaLimits({
        totalCount: 3,
        videoCount: 0,
        mediaType: "image",
        maxTotal: 3,
        maxVideo: 1,
      });
    const video = (): void =>
      checkDraftMediaLimits({
        totalCount: 2,
        videoCount: 1,
        mediaType: "video",
        maxTotal: 3,
        maxVideo: 1,
      });
    try {
      total();
    } catch (err) {
      expect((err as Error).message).toBe("Draft media limit reached");
    }
    try {
      video();
    } catch (err) {
      expect((err as Error).message).toBe("Draft video limit reached");
    }
  });
});
