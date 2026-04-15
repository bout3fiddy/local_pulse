import { describe, expect, it } from 'vitest';
import { draftToStatus, draftToPublishItem } from './publishTypes';
import type { Draft } from '@/lib/api/drafts';

function makeDraft(overrides: Partial<Draft> = {}): Draft {
  return {
    id: 'draft-1',
    user_id: 'user-1',
    status: 'uploading',
    event_data: null,
    metadata: null,
    error_message: null,
    created_at: '2026-04-09T12:00:00Z',
    updated_at: '2026-04-09T12:05:00Z',
    ...overrides,
  } as Draft;
}

describe('draftToStatus', () => {
  it('maps "uploading" to "draft" (not "processing")', () => {
    // Regression: auto-saved drafts have status "uploading" and must show as
    // editable drafts on the dashboard, not as processing items.
    expect(draftToStatus(makeDraft({ status: 'uploading' }))).toBe('draft');
  });

  it('maps "ready" to "draft"', () => {
    expect(draftToStatus(makeDraft({ status: 'ready' }))).toBe('draft');
  });

  it('maps "processing" to "processing"', () => {
    expect(draftToStatus(makeDraft({ status: 'processing' }))).toBe('processing');
  });

  it('maps "failed" to "failed"', () => {
    expect(draftToStatus(makeDraft({ status: 'failed' }))).toBe('failed');
  });
});

describe('draftToPublishItem', () => {
  it('returns kind "draft" with status "draft" for uploading drafts', () => {
    const item = draftToPublishItem(makeDraft({ status: 'uploading' }));
    expect(item.kind).toBe('draft');
    expect(item.status).toBe('draft');
  });

  it('does not show processing status text for uploading drafts', () => {
    const item = draftToPublishItem(makeDraft({ status: 'uploading' }));
    expect(item.statusText).toBeNull();
  });

  it('uses primary_media_url for posterUrl when present', () => {
    // Regression: drafts created via the new /publish/edit flow store media in
    // poster_draft_media (not metadata.poster_url). Without reading
    // primary_media_url, dashboard cards render as empty white tiles.
    const item = draftToPublishItem(
      makeDraft({
        status: 'ready',
        primary_media_url: 'https://signed.example/poster.jpg',
      }),
    );
    expect(item.posterUrl).toBe('https://signed.example/poster.jpg');
  });

  it('falls back to metadata.poster_url when primary_media_url is missing', () => {
    const item = draftToPublishItem(
      makeDraft({
        status: 'ready',
        metadata: { poster_url: 'https://legacy.example/poster.jpg' },
      }),
    );
    expect(item.posterUrl).toBe('https://legacy.example/poster.jpg');
  });

  it('prefers primary_media_url over legacy metadata.poster_url', () => {
    const item = draftToPublishItem(
      makeDraft({
        status: 'ready',
        primary_media_url: 'https://signed.example/poster.jpg',
        metadata: { poster_url: 'https://legacy.example/poster.jpg' },
      }),
    );
    expect(item.posterUrl).toBe('https://signed.example/poster.jpg');
  });
});
