import { render } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import type { PosterMedia } from '@/types/event';
import PosterMediaGallery from './PosterMediaGallery';

vi.mock('@/utils/imageSources', () => ({
  buildPosterGridSources: (src: string) => ({ src, srcSet: '', sizes: '' }),
}));

vi.mock('@/lib/prefetch/network', () => ({
  getNavigatorConnection: () => null,
  shouldPrefetch: () => false,
}));

describe('PosterMediaGallery', () => {
  it('orders media by global sort_order', () => {
    const media: PosterMedia[] = [
      {
        id: 'video-1',
        poster_id: 'poster-1',
        media_type: 'video',
        storage_path: null,
        preview_path: null,
        sort_order: 0,
        is_primary: false,
        width: null,
        height: null,
        duration_seconds: null,
        media_url: '/video.mp4',
        preview_url: '/video.jpg',
      },
      {
        id: 'image-1',
        poster_id: 'poster-1',
        media_type: 'image',
        storage_path: null,
        preview_path: null,
        sort_order: 1,
        is_primary: true,
        width: null,
        height: null,
        duration_seconds: null,
        media_url: '/image.jpg',
        preview_url: '/image.jpg',
      },
    ];

    const { container } = render(() => (
      <PosterMediaGallery media={media} fallbackUrl="/fallback.jpg" title="Poster" />
    ));

    const items = container.querySelectorAll('.poster-media-item');
    expect(items).toHaveLength(2);
    expect(items[0].querySelector('img')?.getAttribute('alt')).toBe('Poster video preview');
    expect(items[1].querySelector('img')?.getAttribute('alt')).toBe('Poster');
  });
});
