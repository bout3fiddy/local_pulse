import { fireEvent, render, screen } from '@solidjs/testing-library';
import { Route, Router } from '@solidjs/router';
import { Suspense } from 'solid-js';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { CatalogResponse } from '@/lib/api/catalog';
import { buildEventSummary } from '@/test-utils/events';
import CatalogHome from './CatalogHome';

const fetchCatalogMock = vi.hoisted(() => vi.fn());
const fetchEventsMock = vi.hoisted(() => vi.fn());

vi.mock('@/lib/api/catalog', () => ({
  fetchCatalog: () => fetchCatalogMock(),
}));

vi.mock('@/lib/api/events', () => ({
  fetchEvents: (...args: unknown[]) => fetchEventsMock(...args),
}));

const SAMPLE_CATALOG: CatalogResponse = {
  total_events: 2015,
  total_cities: 3,
  mcp_url: '/mcp',
  cities: [
    {
      city: 'Amsterdam',
      slug: 'amsterdam',
      country: 'Netherlands',
      venue_count: 120,
      today_count: 55,
      tomorrow_count: 33,
      next_week_count: 98,
      upcoming_count: 1286,
      json_url: '/amsterdam.json',
      ics_url: '/amsterdam.ics',
    },
    {
      city: 'Utrecht',
      slug: 'utrecht',
      country: 'Netherlands',
      venue_count: 55,
      today_count: 9,
      tomorrow_count: 19,
      next_week_count: 75,
      upcoming_count: 729,
      json_url: '/utrecht.json',
      ics_url: '/utrecht.ics',
    },
    {
      city: 'Berlin',
      slug: 'berlin',
      country: 'Germany',
      venue_count: 104,
      today_count: 48,
      tomorrow_count: 41,
      next_week_count: 121,
      upcoming_count: 1104,
      json_url: '/berlin.json',
      ics_url: '/berlin.ics',
    },
  ],
};

function renderCatalogHome() {
  return render(() => (
    <Router root={(props) => props.children}>
      <Route path="/" component={CatalogHome} />
    </Router>
  ));
}

describe('CatalogHome', () => {
  beforeEach(() => {
    fetchCatalogMock.mockReset();
    fetchEventsMock.mockReset();
    fetchCatalogMock.mockResolvedValue(SAMPLE_CATALOG);
    fetchEventsMock.mockResolvedValue({
      events: [
        buildEventSummary({
          poster_id: 'ev-1',
          title: 'Masters of Comedy',
          venue_name: 'Comedy Café',
          venue_city: 'Amsterdam',
          event_datetime: '2026-12-26T21:00:00+01:00',
        }),
      ],
      total: 1,
      has_more: false,
    });
  });

  // First in the file on purpose: later tests start with a remembered catalog.
  it('opens on the described cartoon without waiting for the catalog', async () => {
    fetchCatalogMock.mockReturnValue(new Promise(() => {}));
    fetchEventsMock.mockReturnValue(new Promise(() => {}));
    render(() => (
      <Router root={(props) => <Suspense fallback="Suspended">{props.children}</Suspense>}>
        <Route path="/" component={CatalogHome} />
      </Router>
    ));

    expect(await screen.findByRole('img', { name: /cartoon of a canal/i })).toBeInTheDocument();
    expect(screen.getByText('Checking what’s on')).toBeInTheDocument();
    expect(screen.queryByText('Suspended')).not.toBeInTheDocument();
  });

  it('renders headline, active cities table, directory, and tonight strip', async () => {
    renderCatalogHome();

    expect(await screen.findByRole('heading', { name: /events by city/i })).toBeInTheDocument();
    expect(await screen.findByText(/2,015 upcoming events in 3 cities/i)).toBeInTheDocument();
    expect(screen.getAllByText('Amsterdam').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Berlin').length).toBeGreaterThan(0);
    expect(await screen.findByText('Masters of Comedy')).toBeInTheDocument();
  });

  it('filters cities with the Jump to city input and switches directory to A to Z', async () => {
    renderCatalogHome();

    const jumpInput = await screen.findByPlaceholderText('Pick a city');
    fireEvent.input(jumpInput, { target: { value: 'Ber' } });

    expect(screen.getByRole('option', { name: /berlin/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: /a to z/i }));
    expect(screen.getByRole('tab', { name: /a to z/i })).toHaveAttribute('aria-selected', 'true');
  });

  it('shows the header at once when the cartoon cannot run', async () => {
    // jsdom has no canvas, like a browser with it blocked.
    renderCatalogHome();
    await screen.findByRole('img', { name: /cartoon of a canal/i });
    expect(document.querySelector('.site-header')).toHaveClass('site-header--emergent', 'site-header--revealed');
  });

  it('renders the last catalog immediately on return so scroll can be restored', async () => {
    const first = renderCatalogHome();
    await screen.findByText(/2,015 upcoming events in 3 cities/i);
    first.unmount();

    fetchCatalogMock.mockReturnValue(new Promise(() => {}));
    renderCatalogHome();
    expect(screen.getByText(/2,015 upcoming events in 3 cities/i)).toBeInTheDocument();
  });

  it('keeps the page and offers a retry when the catalog fails', async () => {
    fetchCatalogMock.mockRejectedValue(new Error('offline'));
    renderCatalogHome();

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Couldn’t load the city list just now.',
    );
    expect(screen.getByRole('heading', { name: /events by city/i })).toBeInTheDocument();
  });

  it('labels next_week_count as the rolling seven days it counts', async () => {
    renderCatalogHome();

    expect(await screen.findByText('Next 7 days')).toBeInTheDocument();
    expect(screen.queryByText('Next week')).not.toBeInTheDocument();
  });

  it('switches tonight country with inline tabs instead of a native select', async () => {
    renderCatalogHome();

    const nlTab = await screen.findByRole('tab', { name: 'Netherlands' });
    const deTab = screen.getByRole('tab', { name: 'Germany' });
    expect(document.querySelector('select')).toBeNull();
    expect(nlTab).toHaveAttribute('aria-selected', 'true');
    expect(deTab).toHaveAttribute('aria-selected', 'false');

    fireEvent.click(deTab);
    expect(deTab).toHaveAttribute('aria-selected', 'true');
    expect(nlTab).toHaveAttribute('aria-selected', 'false');
  });

  it('omits cities with zero today events from the most active cities table', async () => {
    fetchCatalogMock.mockResolvedValue({
      ...SAMPLE_CATALOG,
      total_cities: 4,
      cities: [
        ...SAMPLE_CATALOG.cities,
        {
          city: 'Eindhoven',
          slug: 'eindhoven',
          country: 'Netherlands',
          venue_count: 14,
          today_count: 0,
          tomorrow_count: 5,
          next_week_count: 20,
          upcoming_count: 900,
          json_url: '/eindhoven.json',
          ics_url: '/eindhoven.ics',
        },
      ],
    });
    const { container } = renderCatalogHome();

    await screen.findByText('Eindhoven');
    const activeTable = container.querySelector('.catalog-active-table');
    expect(activeTable).not.toBeNull();
    expect(activeTable?.textContent).toContain('Amsterdam');
    expect(activeTable?.textContent).not.toContain('Eindhoven');
  });
});
