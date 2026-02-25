import { fireEvent, render, screen, waitFor } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import type { EventSummary } from '@/types/event';
import PosterGrid, { buildPaginationItems, getPosterMasonryColumnCount } from './PosterGrid';

vi.mock('./PosterCard', () => ({
  default: (props: { event: EventSummary }) => (
    <div data-testid={`poster-${props.event.poster_id}`} />
  ),
}));

vi.mock('./PosterCardSkeleton', () => ({
  default: () => <div data-testid="poster-skeleton" />,
}));

const BASE_EVENT: EventSummary = {
  poster_id: 'poster-1',
  title: 'Test Event',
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
  poster_url: '/poster.jpg',
  poster_media: [],
  is_recurring: false,
  recurrence_pattern: null,
  is_multi_day: false,
  is_series_instance: false,
  series_name: null,
  is_rejected: false,
  rejection_reason: null,
  rejection_details: null,
};

function createEvents(count: number): EventSummary[] {
  return Array.from({ length: count }, (_, index) => ({
    ...BASE_EVENT,
    poster_id: `poster-${index + 1}`,
    title: `Event ${index + 1}`,
  }));
}

function setViewportWidth(width: number) {
  Object.defineProperty(globalThis.window, 'innerWidth', {
    value: width,
    writable: true,
  });
}

function setOrientation(isLandscape: boolean) {
  Object.defineProperty(globalThis.window, 'matchMedia', {
    configurable: true,
    writable: true,
    value: vi.fn().mockImplementation((query: string) => ({
      matches: query === '(orientation: landscape)' ? isLandscape : false,
      media: query,
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  });
}

function createRect(top: number): DOMRect {
  return {
    x: 0,
    y: top,
    width: 100,
    height: 40,
    top,
    left: 0,
    right: 100,
    bottom: top + 40,
    toJSON: () => ({}),
  } as DOMRect;
}

describe('getPosterMasonryColumnCount', () => {
  it('matches the CSS masonry breakpoints', () => {
    expect(getPosterMasonryColumnCount(0)).toBe(2);
    expect(getPosterMasonryColumnCount(639)).toBe(2);
    expect(getPosterMasonryColumnCount(640)).toBe(2);
    expect(getPosterMasonryColumnCount(899)).toBe(2);
    expect(getPosterMasonryColumnCount(900)).toBe(3);
    expect(getPosterMasonryColumnCount(1199)).toBe(3);
    expect(getPosterMasonryColumnCount(1200)).toBe(4);
    expect(getPosterMasonryColumnCount(1499)).toBe(4);
    expect(getPosterMasonryColumnCount(1500)).toBe(5);
  });

  it('uses 3 columns for sub-900 landscape layouts', () => {
    expect(getPosterMasonryColumnCount(640, true)).toBe(3);
    expect(getPosterMasonryColumnCount(899, true)).toBe(3);
  });
});

describe('PosterGrid pagination', () => {
  it('does not paginate when mobile portrait fits 10 rows (2 columns = 20 items)', () => {
    setViewportWidth(390);
    setOrientation(false);
    render(() => <PosterGrid events={createEvents(20)} loading={false} />);

    expect(screen.getAllByTestId(/poster-poster-/i)).toHaveLength(20);
    expect(screen.queryByRole('navigation', { name: /poster pages/i })).toBeNull();
  });

  it('paginates on mobile portrait when exceeding 20 items', async () => {
    setViewportWidth(390);
    setOrientation(false);
    render(() => <PosterGrid events={createEvents(21)} loading={false} />);

    expect(screen.getAllByTestId(/poster-poster-/i)).toHaveLength(20);
    expect(screen.queryByTestId('poster-poster-21')).toBeNull();
    expect(screen.getByRole('navigation', { name: /poster pages/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /go to page 2/i }));

    await waitFor(() => {
      expect(screen.getByTestId('poster-poster-21')).toBeInTheDocument();
    });
  });

  it('paginates on mobile landscape after 9 items (3 columns x 3 rows)', async () => {
    setViewportWidth(700);
    setOrientation(true);
    render(() => <PosterGrid events={createEvents(10)} loading={false} />);

    expect(screen.getAllByTestId(/poster-poster-/i)).toHaveLength(9);
    expect(screen.queryByTestId('poster-poster-10')).toBeNull();
    expect(screen.getByRole('navigation', { name: /poster pages/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /go to page 2/i }));

    await waitFor(() => {
      expect(screen.getByTestId('poster-poster-10')).toBeInTheDocument();
    });
  });

  it('does not paginate when results fit within 3 rows', () => {
    // 4 columns => 12 items per page (3 rows)
    setViewportWidth(1200);
    setOrientation(false);
    render(() => <PosterGrid events={createEvents(12)} loading={false} />);

    expect(screen.getAllByTestId(/poster-poster-/i)).toHaveLength(12);
    expect(screen.queryByRole('navigation', { name: /poster pages/i })).toBeNull();
  });

  it('paginates when results would require a 4th row', async () => {
    // 4 columns => 12 items per page (3 rows)
    setViewportWidth(1200);
    setOrientation(false);
    render(() => <PosterGrid events={createEvents(13)} loading={false} />);

    expect(screen.getAllByTestId(/poster-poster-/i)).toHaveLength(12);
    expect(screen.queryByTestId('poster-poster-13')).toBeNull();

    const nav = screen.getByRole('navigation', { name: /poster pages/i });
    expect(nav).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /go to page 2/i }));

    await waitFor(() => {
      expect(screen.getByTestId('poster-poster-13')).toBeInTheDocument();
    });
  });

  it('adjusts pagination when the viewport grows (more columns => more items per page)', async () => {
    setViewportWidth(1200);
    setOrientation(false);
    render(() => <PosterGrid events={createEvents(13)} loading={false} />);
    expect(screen.getByRole('navigation', { name: /poster pages/i })).toBeInTheDocument();

    // 5 columns => 15 items per page; pagination should disappear.
    setViewportWidth(1600);
    fireEvent(window, new Event('resize'));

    await waitFor(() => {
      expect(screen.queryByRole('navigation', { name: /poster pages/i })).toBeNull();
      expect(screen.getAllByTestId(/poster-poster-/i)).toHaveLength(13);
    });
  });

  it('preserves scroll position when switching pages', async () => {
    let scrollY = 900;
    Object.defineProperty(window, 'scrollY', {
      configurable: true,
      get: () => scrollY,
    });

    const scrollToSpy = vi
      .spyOn(window, 'scrollTo')
      .mockImplementation((options?: ScrollToOptions | number) => {
        if (typeof options === 'number') {
          scrollY = options;
          return;
        }
        if (options && typeof options.top === 'number') {
          scrollY = options.top;
        }
      });

    setViewportWidth(1200);
    setOrientation(false);
    render(() => <PosterGrid events={createEvents(13)} loading={false} />);

    fireEvent.click(screen.getByRole('button', { name: /go to page 2/i }));

    await waitFor(() => {
      expect(screen.getByTestId('poster-poster-13')).toBeInTheDocument();
    });

    expect(scrollToSpy).toHaveBeenCalled();
    expect(scrollY).toBe(900);

    scrollToSpy.mockRestore();
  });

  it('keeps pagination controls anchored when returning to a longer page', async () => {
    let scrollY = 900;
    Object.defineProperty(window, 'scrollY', {
      configurable: true,
      get: () => scrollY,
    });

    const scrollToSpy = vi
      .spyOn(window, 'scrollTo')
      .mockImplementation((options?: ScrollToOptions | number) => {
        if (typeof options === 'number') {
          scrollY = options;
          return;
        }
        if (options && typeof options.top === 'number') {
          scrollY = options.top;
        }
      });

    setViewportWidth(1200);
    setOrientation(false);
    render(() => <PosterGrid events={createEvents(13)} loading={false} />);

    const pagination = screen.getByRole('navigation', { name: /poster pages/i });
    const paginationTopSpy = vi.spyOn(pagination, 'getBoundingClientRect').mockImplementation(() => {
      const page1Active = screen
        .getByRole('button', { name: /go to page 1/i })
        .getAttribute('aria-current')
        ? true
        : false;
      // Simulate page 1 placing pagination much lower than page 2.
      return createRect(page1Active ? 700 : 250);
    });

    // Go to page 2.
    fireEvent.click(screen.getByRole('button', { name: /go to page 2/i }));

    await waitFor(() => {
      expect(screen.getByTestId('poster-poster-13')).toBeInTheDocument();
    });

    // After switching to page 2, the viewport adjusts to keep pagination at the same top offset.
    expect(scrollY).toBe(450);

    // Navigate back; viewport should return so page 1 pagination remains at the same viewport offset.
    fireEvent.click(screen.getByRole('button', { name: /go to page 1/i }));

    await waitFor(() => {
      expect(screen.getByTestId('poster-poster-1')).toBeInTheDocument();
    });

    expect(scrollY).toBe(900);

    paginationTopSpy.mockRestore();
    scrollToSpy.mockRestore();
  });
});

describe('buildPaginationItems', () => {
  it('shows all pages for small totals', () => {
    expect(buildPaginationItems(1, 1)).toEqual([1]);
    expect(buildPaginationItems(8, 1)).toEqual([1, 2, 3, 4, 5, 6, 7, 8]);
  });

  it('shows 3 pages on either side of an ellipsis (examples)', () => {
    expect(buildPaginationItems(11, 2)).toEqual([1, 2, 3, 'ellipsis', 9, 10, 11]);
    expect(buildPaginationItems(14, 5)).toEqual([4, 5, 6, 'ellipsis', 12, 13, 14]);
    expect(buildPaginationItems(14, 13)).toEqual([1, 2, 3, 'ellipsis', 12, 13, 14]);
  });

  it('removes the ellipsis when the gap is small', () => {
    // Adjacent clusters: 9..11 and 12..14
    expect(buildPaginationItems(14, 10)).toEqual([9, 10, 11, 12, 13, 14]);

    // Single missing page: include it instead of "..."
    expect(buildPaginationItems(14, 9)).toEqual([8, 9, 10, 11, 12, 13, 14]);
  });
});
