import { describe, expect, it } from 'vitest';
import type { DraftMedia } from '@/lib/api/drafts';
import { buildLegacyDraftMediaItem, mapDraftMediaItems } from './uploadStateUtils';

describe('uploadStateUtils', () => {
  it('maps draft media payloads into sorted upload media items', () => {
    const media: DraftMedia[] = [
      {
        id: 'media-b',
        draft_id: 'draft-1',
        media_type: 'video',
        storage_path: 'storage/video.mp4',
        preview_path: null,
        sort_order: 2,
        is_primary: false,
        media_url: 'https://cdn.example/video.mp4',
        preview_url: null,
      },
      {
        id: 'media-a',
        draft_id: 'draft-1',
        media_type: 'image',
        storage_path: 'storage/image.jpg',
        preview_path: 'preview/image.jpg',
        sort_order: 1,
        is_primary: true,
        media_url: 'https://cdn.example/image.jpg',
        preview_url: 'https://cdn.example/preview-image.jpg',
      },
    ];

    const result = mapDraftMediaItems(media);

    expect(result).toHaveLength(2);
    expect(result[0]).toMatchObject({
      id: 'media-a',
      file: null,
      previewUrl: 'https://cdn.example/preview-image.jpg',
      storagePath: 'storage/image.jpg',
      mediaType: 'image',
      sortOrder: 1,
      isPrimary: true,
      draftMediaId: 'media-a',
    });
    expect(result[1]).toMatchObject({
      id: 'media-b',
      previewUrl: 'https://cdn.example/video.mp4',
      mediaType: 'video',
      sortOrder: 2,
      isPrimary: false,
      draftMediaId: 'media-b',
    });
  });

  it('builds a legacy image media item for draft-image fallback paths', () => {
    const item = buildLegacyDraftMediaItem('drafts/img/path.jpg', 'https://cdn.example/path.jpg');

    expect(item).toMatchObject({
      file: null,
      previewUrl: 'https://cdn.example/path.jpg',
      storagePath: 'drafts/img/path.jpg',
      mediaType: 'image',
      sortOrder: 0,
      isPrimary: true,
      draftMediaId: null,
    });
    expect(typeof item.id).toBe('string');
    expect(item.id.length).toBeGreaterThan(0);
  });
});
