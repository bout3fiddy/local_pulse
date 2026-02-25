import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import type { EventSummary } from '@/types/event';
import PosterImage from './PosterImage';

const mockBuildPosterGridSources = vi.hoisted(() => vi.fn());

vi.mock('@/utils/imageSources', () => ({
  buildPosterGridSources: (url: string) => mockBuildPosterGridSources(url),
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
    expect(mockBuildPosterGridSources).toHaveBeenCalledWith('/api/posters/1.jpg');
  });
});
