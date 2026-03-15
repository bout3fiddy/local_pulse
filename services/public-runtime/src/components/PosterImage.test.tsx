import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import type { EventSummary } from '@/types/event';
import PosterImage from './PosterImage';

const mockBuildPosterGridSources = vi.hoisted(() =>
  vi.fn((url: string, _options?: unknown) => ({ src: url, srcSet: '', sizes: '' }))
);
const mockPosterDerivativesEnabled = vi.hoisted(() => vi.fn(() => false));

vi.mock('@/utils/imageSources', () => ({
  buildPosterGridSources: (url: string, options?: unknown) =>
    mockBuildPosterGridSources(url, options),
  posterDerivativesEnabled: () => mockPosterDerivativesEnabled(),
}));

const buildEvent = (posterId: string): EventSummary => ({
  poster_id: posterId,
  title: `Event ${posterId}`,
  schedule: null,
  event_datetime: null,
  event_datetimes: null,
  location: null,
  venue_name: null,
  venue_city: null,
  venue_maps_url: null,
  performers: null,
  pricing: null,
  overall_theme: null,
  atmosphere: null,
  atmosphere_tags: null,
  event_type: null,
  poster_url: `/api/posters/${posterId}.jpg`,
  poster_media: [],
  is_recurring: false,
  recurrence_pattern: null,
  is_multi_day: false,
  is_series_instance: false,
  series_name: null,
  is_rejected: false,
  rejection_reason: null,
  rejection_details: null,
});

describe('PosterImage', () => {
  beforeEach(() => {
    mockBuildPosterGridSources.mockReset();
    mockPosterDerivativesEnabled.mockReset();
    mockPosterDerivativesEnabled.mockReturnValue(false);
  });

  it('applies responsive poster sources', () => {
    mockBuildPosterGridSources.mockReturnValue({
      src: '/api/posters/1.jpg',
      srcSet: '/api/posters/1-320.jpg 320w',
      sizes: '(max-width: 640px) 100vw, 50vw',
    });

    render(() => <PosterImage event={buildEvent('1')} />);

    const img = screen.getByRole('img', { name: 'Event 1' });
    expect(img).toHaveAttribute('src', '/api/posters/1.jpg');
    expect(img).toHaveAttribute('srcset', '/api/posters/1-320.jpg 320w');
    expect(img).toHaveAttribute('sizes', '(max-width: 640px) 100vw, 50vw');
    expect(mockBuildPosterGridSources).toHaveBeenCalledWith('/api/posters/1.jpg', undefined);
  });

  it('passes eager image-first behavior through to gallery-backed cards', () => {
    const event = buildEvent('1');
    event.poster_media = [
      {
        id: 'video-1',
        poster_id: '1',
        media_type: 'video',
        storage_path: null,
        preview_path: null,
        sort_order: 0,
        is_primary: true,
        width: null,
        height: null,
        duration_seconds: null,
        media_url: '/api/posters/1.mp4',
        preview_url: '/api/posters/1-preview.jpg',
      },
    ];

    render(() => <PosterImage event={event} eager />);

    const preview = screen.getByRole('img', { name: 'Event 1 video preview' });
    expect(preview).toHaveAttribute('loading', 'eager');
    expect(preview).toHaveAttribute('decoding', 'sync');
    expect(preview).toHaveAttribute('fetchpriority', 'high');
    expect(mockBuildPosterGridSources).toHaveBeenCalledWith('/api/posters/1-preview.jpg', {
      useDerivatives: false,
    });
  });
});
