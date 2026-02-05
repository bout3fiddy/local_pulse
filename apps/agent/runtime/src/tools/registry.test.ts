import { describe, expect, test } from 'bun:test';
import { Value } from '@sinclair/typebox/value';

import {
  resolveBuildSearchPlanPayload,
  resolveRankBatchContext,
  setDefaultSearchPlanInputs,
  toolSchemas,
} from './registry';

describe('buildSearchPlanSchema', () => {
  test('accepts extraContext-only payload and resolves metadata/vision', () => {
    const extraContext = JSON.stringify({
      page_metadata: { post_url: 'https://example.com/post' },
      vision: { events: [{ title: 'Test Event' }] },
    });

    const errors = [
      ...Value.Errors(toolSchemas.buildSearchPlanSchema, {
        extraContext,
      }),
    ];
    expect(errors.length).toBe(0);

    const resolved = resolveBuildSearchPlanPayload({ extraContext });
    expect(resolved.pageMetadata).toEqual({ post_url: 'https://example.com/post' });
    expect(resolved.visionResult).toEqual({ events: [{ title: 'Test Event' }] });
  });

  test('prefers explicit pageMetadata over extraContext', () => {
    const extraContext = JSON.stringify({
      page_metadata: { post_url: 'https://example.com/post' },
    });

    const resolved = resolveBuildSearchPlanPayload({
      pageMetadata: { post_url: 'https://override.test/post' },
      extraContext,
    });
    expect(resolved.pageMetadata).toEqual({ post_url: 'https://override.test/post' });
  });

  test('falls back to cached page metadata when missing', () => {
    setDefaultSearchPlanInputs({
      pageMetadata: { post_url: 'https://cached.example/post' },
      visionResult: { events: [{ title: 'Cached Event' }] },
    });

    const resolved = resolveBuildSearchPlanPayload({});
    expect(resolved.pageMetadata).toEqual({ post_url: 'https://cached.example/post' });
    expect(resolved.visionResult).toEqual({ events: [{ title: 'Cached Event' }] });
  });
});

describe('rankCandidatesBatch context fallback', () => {
  test('falls back to last context when missing', () => {
    const initial = resolveRankBatchContext({ context: { event_name: 'Slim Jungle' } });
    expect(initial).toEqual({ event_name: 'Slim Jungle' });

    const fallback = resolveRankBatchContext({});
    expect(fallback).toEqual({ event_name: 'Slim Jungle' });
  });
});
