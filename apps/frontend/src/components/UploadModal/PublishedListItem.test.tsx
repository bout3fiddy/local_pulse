import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import type { UserPoster } from '@/lib/api/events';
import PublishedListItem from './PublishedListItem';

const mockBuildPosterGridSources = vi.hoisted(() => vi.fn());

vi.mock('@/utils/imageSources', () => ({
  buildPosterGridSources: (url: string) => mockBuildPosterGridSources(url),
}));

describe('PublishedListItem', () => {
  beforeEach(() => {
    mockBuildPosterGridSources.mockReset();
  });

  it('uses responsive poster sources when available', () => {
    mockBuildPosterGridSources.mockReturnValue({
      src: '/api/posters/1.jpg',
      srcSet: '/api/posters/1-320.jpg 320w',
      sizes: '64px',
    });

    const poster: UserPoster = {
      poster_id: 'poster-1',
      poster_url: '/api/posters/1.jpg',
      title: 'Poster Title',
      venue_name: 'Venue',
      venue_city: 'City',
      event_date: null,
      status: 'published',
      created_at: new Date().toISOString(),
    };

    render(() => (
      <PublishedListItem
        poster={poster}
        onDelete={async () => undefined}
        onSelect={() => undefined}
      />
    ));

    const img = screen.getByRole('img', { name: 'Poster Title' });
    expect(img).toHaveAttribute('src', '/api/posters/1.jpg');
    expect(img).toHaveAttribute('srcset', '/api/posters/1-320.jpg 320w');
    expect(img).toHaveAttribute('sizes', '64px');
    expect(mockBuildPosterGridSources).toHaveBeenCalledWith('/api/posters/1.jpg');
  });
});
