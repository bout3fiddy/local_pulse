import { fireEvent, render, screen, waitFor } from '@solidjs/testing-library';
import { Route, Router } from '@solidjs/router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { CatalogResponse, CityCatalogResponse } from '@/lib/api/catalog';
import { ApiError } from '@/lib/api/client';
import { buildEventSummary } from '@/test-utils/events';
import { addDaysToKey, getZonedDayKey } from './catalogTimeUtils';
import CityView from './CityView';

const fetchCityCatalogMock = vi.hoisted(() => vi.fn());
const fetchCatalogMock = vi.hoisted(() => vi.fn());

vi.mock('@/lib/api/catalog', () => ({
  fetchCityCatalog: (slug: string) => fetchCityCatalogMock(slug),
  fetchCatalog: () => fetchCatalogMock(),
}));

function buildCityPayload(): CityCatalogResponse {
  const today = getZonedDayKey(new Date()) ?? '2026-12-26';
  const tomorrow = addDaysToKey(today, 1);
  const inThreeDays = addDaysToKey(today, 3);

  return {
    city: 'Amsterdam',
    slug: 'amsterdam',
    country: 'Netherlands',
    venue_count: 120,
    total_upcoming: 5,
    json_url: '/amsterdam.json',
    ics_url: '/amsterdam.ics',
    events: [
      buildEventSummary({
        poster_id: 'e-morning',
        title: 'Morning Exhibition',
        venue_name: 'Stedelijk',
        venue_city: 'Amsterdam',
        event_type: 'exhibition',
        event_datetime: `${today}T11:00:00+01:00`,
        pricing: { free: true, price_unknown: false },
      }),
      buildEventSummary({
        poster_id: 'e-evening',
        title: 'Cocktails & Comedy',
        venue_name: 'Comedy Café',
        venue_city: 'Amsterdam',
        event_type: 'comedy',
        event_datetime: `${today}T18:30:00+01:00`,
        pricing: { amount: 18.5, currency: 'EUR', free: false, price_unknown: false },
      }),
      buildEventSummary({
        poster_id: 'e-late',
        title: 'Hang Youth: Hardkoor Nachtmis',
        venue_name: 'Paradiso',
        venue_city: 'Amsterdam',
        event_type: 'concert',
        event_datetime: `${today}T22:00:00+01:00`,
        pricing: { amount: 31.3, currency: 'EUR', free: false, price_unknown: false },
      }),
      buildEventSummary({
        poster_id: 'e-tomorrow',
        title: 'The Vinyl Countdown Record Market',
        venue_name: 'De Hallen',
        venue_city: 'Amsterdam',
        event_type: 'market',
        event_datetime: `${tomorrow}T11:00:00+01:00`,
        pricing: { free: true, price_unknown: false },
        tags: ['family-friendly'],
      }),
      buildEventSummary({
        poster_id: 'e-later',
        title: 'Puppet Theatre Afternoon',
        venue_name: 'De Krakeling',
        venue_city: 'Amsterdam',
        event_type: 'theatre',
        event_datetime: `${inThreeDays}T14:00:00+01:00`,
        pricing: { amount: 12, currency: 'EUR', free: false, price_unknown: false },
        tags: ['family-friendly'],
      }),
    ],
  };
}

const SAMPLE_CATALOG: CatalogResponse = {
  total_events: 4,
  total_cities: 1,
  mcp_url: '/mcp',
  cities: [
    {
      city: 'Amsterdam',
      slug: 'amsterdam',
      country: 'Netherlands',
      venue_count: 120,
      today_count: 3,
      tomorrow_count: 1,
      next_week_count: 0,
      upcoming_count: 4,
      json_url: '/amsterdam.json',
      ics_url: '/amsterdam.ics',
    },
  ],
};

function renderCityView(query = '') {
  window.history.pushState({}, '', `/cities/amsterdam${query}`);
  return render(() => (
    <Router root={(props) => props.children}>
      <Route path="/cities/:citySlug" component={CityView} />
    </Router>
  ));
}

describe('CityView', () => {
  beforeEach(() => {
    fetchCityCatalogMock.mockReset();
    fetchCatalogMock.mockReset();
    fetchCityCatalogMock.mockResolvedValue(buildCityPayload());
    fetchCatalogMock.mockResolvedValue(SAMPLE_CATALOG);
  });

  it('renders city heading, evening & late buckets, collapsed before-18:00 accordion, and tomorrow rows', async () => {
    renderCityView();

    expect(await screen.findByRole('heading', { name: 'Amsterdam', level: 1 })).toBeInTheDocument();
    expect(await screen.findByText('Cocktails & Comedy')).toBeInTheDocument();
    expect(screen.getByText('Hang Youth: Hardkoor Nachtmis')).toBeInTheDocument();
    expect(screen.getByText('The Vinyl Countdown Record Market')).toBeInTheDocument();

    // Before 18:00 event starts collapsed
    expect(screen.queryByText('Morning Exhibition')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /before 18:00/i }));
    expect(screen.getByText('Morning Exhibition')).toBeInTheDocument();
  });

  it('filters by kind tab, family friendly, and free toggle buttons', async () => {
    renderCityView();

    await screen.findByText('Cocktails & Comedy');

    fireEvent.click(screen.getByRole('tab', { name: /concert/i }));
    expect(screen.getByText('Hang Youth: Hardkoor Nachtmis')).toBeInTheDocument();
    expect(screen.queryByText('Cocktails & Comedy')).not.toBeInTheDocument();

    // Reset to Everything and toggle Free
    fireEvent.click(screen.getByRole('tab', { name: /everything/i }));
    const freeBtn = screen.getByRole('button', { name: /^free/i });
    fireEvent.click(freeBtn);
    expect(freeBtn).toHaveAttribute('aria-pressed', 'true');

    expect(screen.queryByText('Cocktails & Comedy')).not.toBeInTheDocument();
    expect(screen.getByText('The Vinyl Countdown Record Market')).toBeInTheDocument();

    // Toggle Family friendly button (0 today, 1 tomorrow, 1 in 3 days -> auto-refocuses to tomorrow and continues into following days)
    fireEvent.click(freeBtn);
    const familyBtn = screen.getByRole('button', { name: /^family friendly/i });
    fireEvent.click(familyBtn);
    expect(familyBtn).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByText('The Vinyl Countdown Record Market')).toBeInTheDocument();
    expect(screen.getByText('Puppet Theatre Afternoon')).toBeInTheDocument();

    // Undoing Family friendly restores the original Today view
    fireEvent.click(familyBtn);
    expect(familyBtn).toHaveAttribute('aria-pressed', 'false');
    expect(screen.getByText('Cocktails & Comedy')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /back to today/i })).not.toBeInTheDocument();
  });

  it('keeps the kind and Free filters when the date changes', async () => {
    renderCityView();
    await screen.findByText('Cocktails & Comedy');

    // The only market is tomorrow, so the date moves by itself.
    fireEvent.click(screen.getByRole('tab', { name: /market/i }));
    await waitFor(() => expect(window.location.search).toContain('date='));
    expect(screen.getByRole('tab', { name: /market/i })).toHaveAttribute('aria-selected', 'true');
    expect(screen.queryByText('Puppet Theatre Afternoon')).not.toBeInTheDocument();
  });

  it('keeps a Free link filtered after loading', async () => {
    renderCityView('?free=1');
    expect(await screen.findByText('The Vinyl Countdown Record Market')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^free/i })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.queryByText('Cocktails & Comedy')).not.toBeInTheDocument();
  });

  it('draws the empty stage only when filters leave zero matching events', async () => {
    const { container } = renderCityView();
    await screen.findByText('Cocktails & Comedy');
    expect(container.querySelector('.city-empty-art')).not.toBeInTheDocument();

    // Combining Family friendly + concert leaves 0 events on any date
    fireEvent.click(screen.getByRole('button', { name: /^family friendly/i }));
    fireEvent.click(screen.getByRole('tab', { name: /concert/i }));
    expect(container.querySelector('.city-empty-art')).toBeInTheDocument();
  });

  it('keeps the page and offers a retry when the city feed fails', async () => {
    fetchCityCatalogMock.mockRejectedValue(new ApiError('Catalog request failed: 500', 500));
    renderCityView();

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Couldn’t load this city just now.',
    );
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Amsterdam', level: 1 })).toBeInTheDocument();
    expect(screen.queryByRole('tab', { name: /everything/i })).not.toBeInTheDocument();
  });

  it('points to the city list when the city is unknown', async () => {
    fetchCityCatalogMock.mockRejectedValue(new ApiError('Catalog request failed: 404', 404));
    renderCityView();

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Nothing listed for this city yet.',
    );
    expect(screen.getByRole('link', { name: 'See all cities' })).toHaveAttribute('href', '/');
  });

  it('swaps a poster that fails to load for a plain block', async () => {
    const { container } = renderCityView();
    await screen.findByText('Cocktails & Comedy');

    const before = container.querySelectorAll('img.city-event-thumb').length;
    fireEvent.error(container.querySelector('img.city-event-thumb')!);

    expect(container.querySelectorAll('img.city-event-thumb')).toHaveLength(before - 1);
    expect(container.querySelectorAll('.catalog-poster-placeholder')).toHaveLength(1);
  });

  it('restores filters, date selection, and scroll position from history state on Back', async () => {
    const scrollToSpy = vi.spyOn(window, 'scrollTo').mockImplementation(() => {});
    const first = renderCityView();
    await screen.findByText('Cocktails & Comedy');

    fireEvent.click(screen.getByRole('button', { name: /^family friendly/i }));
    expect(screen.getByText('The Vinyl Countdown Record Market')).toBeInTheDocument();

    // Simulate user scrolling down before navigating away
    window.history.replaceState(
      {
        ...(window.history.state as Record<string, unknown>),
        __lpCityView: {
          ...(window.history.state as { __lpCityView: Record<string, unknown> }).__lpCityView,
          scrollY: 640,
        },
      },
      '',
    );
    first.unmount();

    // Re-mounting on the same history entry (browser Back) restores filters & scroll
    render(() => (
      <Router root={(props) => props.children}>
        <Route path="/cities/:citySlug" component={CityView} />
      </Router>
    ));

    expect(screen.getByRole('button', { name: /^family friendly/i })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    expect(screen.getByText('The Vinyl Countdown Record Market')).toBeInTheDocument();
    await new Promise((r) => window.requestAnimationFrame(r));
    expect(scrollToSpy).toHaveBeenCalledWith(0, 640);
    scrollToSpy.mockRestore();
  });
});
