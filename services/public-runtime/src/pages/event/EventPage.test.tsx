import { fireEvent, render, screen } from '@solidjs/testing-library';
import { Route, Router } from '@solidjs/router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { EventDetail } from '@localpulse/api-contracts';
import { buildEventSummary } from '@/test-utils/events';
import { ApiError } from '@/lib/api/client';
import EventPage from './EventPage';

const fetchEventDetailBySlugMock = vi.hoisted(() => vi.fn());
const fetchEventsMock = vi.hoisted(() => vi.fn());
const shareEventLinkMock = vi.hoisted(() => vi.fn());

vi.mock('@/lib/api/events', () => ({
  fetchEventDetailBySlug: (slug: string, opts?: unknown) =>
    fetchEventDetailBySlugMock(slug, opts),
  fetchEvents: (query: unknown) => fetchEventsMock(query),
}));

vi.mock('@/utils/share', () => ({
  shareEventLink: (ev: unknown) => shareEventLinkMock(ev),
}));

function makeEventDetail(overrides: Partial<EventDetail> = {}): EventDetail {
  return {
    event: {
      event_id: 'ev-1',
      title: 'Midnight Synthesis',
      description: 'First paragraph with [DJ Nova](@artist).',
      description_paragraphs: ['Second paragraph with **bold** detail.'],
      schedule: null,
      event_datetime: '2027-01-02T23:00:00+01:00',
      event_datetimes: ['2027-01-02T23:00:00+01:00'],
      event_datetime_ranges: [
        {
          start: '2027-01-02T23:00:00+01:00',
          stop: '2027-01-03T05:00:00+01:00',
        },
      ],
      performers: ['DJ Nova'],
      lineup_text: null,
      embed_urls: [
        {
          url: 'https://open.spotify.com/artist/7JksKqLDuYE8QYj2WjiNQr',
          platform: 'spotify',
          context: 'headliner',
        },
      ],
      pricing: { min: 10, max: 20, currency: 'EUR', free: false, price_unknown: false },
      event_page_url: null,
      event_type: 'club_night',
      is_recurring: false,
      recurrence_pattern: null,
      is_cancelled: false,
      is_sold_out: false,
      is_postponed: false,
      is_multi_day: false,
      is_series_instance: false,
      series_name: null,
      tags: ['Club Night', 'techno', 'ambient'],
    },
    poster: {
      poster_id: 'poster-1',
      status: 'compiled',
      poster_text: null,
      visual_style: null,
      atmosphere: null,
      tags: null,
      target_audience: null,
      audience_tags: null,
      website_url: null,
      website_source: null,
      user_provided_urls: null,
      ticketing_url: 'https://www.paradiso.nl/tickets/midnight',
      vision_status: null,
      vision_completed_at: null,
      enriched_at: null,
    },
    poster_url: 'https://cdn.example.com/posters/original.jpg',
    poster_media: [
      {
        id: 'm-1',
        poster_id: 'poster-1',
        media_type: 'image',
        sort_order: 0,
        is_primary: true,
        width: 1200,
        height: 1600,
        duration_seconds: null,
        media_url: 'https://cdn.example.com/posters/original.jpg',
        preview_url: null,
      },
    ],
    entities: [
      {
        entity_id: 'ent-1',
        name: 'DJ Nova',
        entity_type: 'artist',
        event_role: 'live_act',
        description: 'Hardware techno producer from Rotterdam.',
        links: [
          { type: 'instagram', url: 'https://instagram.com/djnova' },
          { type: 'youtube', url: 'https://youtube.com/@djnova' },
          { type: 'spotify', url: 'https://open.spotify.com/artist/7JksKqLDuYE8QYj2WjiNQr' },
        ],
      },
    ],
    venue_name: 'Paradiso',
    venue_city: 'Amsterdam',
    venue_maps_url: 'https://maps.google.com/?q=Paradiso',
    ...overrides,
  };
}

function renderEventPage(path = '/events/amsterdam/e/midnight-synthesis--poster-1') {
  window.history.pushState({}, '', path);
  return render(() => (
    <Router root={(props) => props.children}>
      <Route path="/events/:citySlug/e/:eventSlug" component={EventPage} />
      <Route path="/events/e/:eventSlug" component={EventPage} />
    </Router>
  ));
}

describe('EventPage', () => {
  beforeEach(() => {
    fetchEventDetailBySlugMock.mockReset();
    fetchEventsMock.mockReset();
    shareEventLinkMock.mockReset();

    fetchEventDetailBySlugMock.mockResolvedValue(makeEventDetail());
    fetchEventsMock.mockResolvedValue({
      events: [
        buildEventSummary({
          poster_id: 'poster-2',
          title: 'Submerged Bass',
          venue_name: 'Garage Noord',
          venue_city: 'Amsterdam',
          event_type: 'club_night',
          event_datetime: '2027-01-03T23:00:00+01:00',
          pricing: { amount: 15, currency: 'EUR', free: false, price_unknown: false },
        }),
        buildEventSummary({
          poster_id: 'poster-3',
          title: 'Analog Pulse',
          venue_name: 'RADION',
          venue_city: 'Amsterdam',
          event_type: 'club_night',
          event_datetime: '2027-01-04T23:00:00+01:00',
          pricing: { free: true, price_unknown: false },
        }),
      ],
    });
    shareEventLinkMock.mockResolvedValue('copied');
  });

  it('renders clean editorial facts, visible artist links, no forbidden symbols, and no dead links', async () => {
    const { container } = renderEventPage();

    expect(await screen.findByRole('heading', { name: 'Midnight Synthesis', level: 1 })).toBeInTheDocument();

    // Facts <dl>
    expect(screen.getByText('Saturday 2 January 2027')).toBeInTheDocument();
    expect(screen.getByText('Add to calendar')).toBeInTheDocument();
    expect(screen.getByText('23:00 to 05:00')).toBeInTheDocument();
    expect(screen.getByText('€10 to €20')).toBeInTheDocument();
    expect(screen.getByText('Club night')).toBeInTheDocument();
    // Deduplicated tags (Club Night removed)
    expect(screen.getByText('techno, ambient')).toBeInTheDocument();

    // Venue link with zero stray space before comma
    const venueLink = screen.getByRole('link', { name: 'Paradiso' });
    expect(venueLink.parentElement?.textContent).toBe('Paradiso, Amsterdam');

    // Tickets CTA + hostname (never "Score Tickets")
    const ticketLink = screen.getByRole('link', { name: 'Tickets' });
    expect(ticketLink).toHaveAttribute('href', 'https://www.paradiso.nl/tickets/midnight');
    expect(screen.getByText('paradiso.nl')).toBeInTheDocument();

    // Share button flips to "Link copied"
    const shareBtn = screen.getByRole('button', { name: 'Share' });
    fireEvent.click(shareBtn);
    expect(await screen.findByRole('button', { name: 'Link copied' })).toBeInTheDocument();

    // Description paragraphs together with NO "About this event" heading and NO dead href="#" links
    expect(screen.queryByText(/about this event/i)).not.toBeInTheDocument();
    expect(screen.getByText('First paragraph with DJ Nova.')).toBeInTheDocument();
    expect(screen.getByText('Second paragraph with bold detail.')).toBeInTheDocument();
    expect(container.querySelector('a[href="#"]')).toBeNull();

    // Program omitted because lineup_text is null (NO "Featuring ... at ..." filler)
    expect(screen.queryByRole('heading', { name: 'Program' })).not.toBeInTheDocument();
    expect(container.textContent).not.toContain('Featuring DJ Nova at Paradiso');

    // Line-up renders real visible text links (never hidden on mobile, never icon-only)
    expect(screen.getByRole('heading', { name: 'Line-up', level: 2 })).toBeInTheDocument();
    expect(screen.getByText('Live act')).toBeInTheDocument();
    expect(screen.getByText('Hardware techno producer from Rotterdam.')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Instagram' })).toHaveAttribute('href', 'https://instagram.com/djnova');
    expect(screen.getByRole('link', { name: 'YouTube' })).toHaveAttribute('href', 'https://youtube.com/@djnova');
    expect(screen.getByRole('link', { name: 'Spotify' })).toHaveAttribute(
      'href',
      'https://open.spotify.com/artist/7JksKqLDuYE8QYj2WjiNQr',
    );

    // Embeds section
    expect(screen.getByRole('heading', { name: 'Listen and watch', level: 2 })).toBeInTheDocument();
    const iframe = container.querySelector('iframe');
    expect(iframe).toHaveAttribute('title', 'Spotify embed');

    // Similar events section
    expect(await screen.findByRole('heading', { name: 'Similar events in Amsterdam', level: 2 })).toBeInTheDocument();
    expect(screen.getByText('Submerged Bass')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'All events in Amsterdam' })).toHaveAttribute(
      'href',
      '/cities/amsterdam',
    );

    // Zero forbidden UI symbols anywhere in rendered EventPage text
    const fullText = container.textContent ?? '';
    expect(fullText).not.toContain('·');
    expect(fullText).not.toContain('→');
    expect(fullText).not.toContain('↓');
    expect(fullText).not.toContain('+1D');
    expect(fullText).not.toContain('Score Tickets');
    expect(fullText).not.toContain('Paradiso , Amsterdam');
  });

  it('renders outlined "Ticket page" button and plain Status row when sold out', async () => {
    const base = makeEventDetail();
    fetchEventDetailBySlugMock.mockResolvedValue({
      ...base,
      event: { ...base.event, is_sold_out: true },
    });

    renderEventPage();

    expect(await screen.findByText('Sold out')).toBeInTheDocument();
    const ticketLink = screen.getByRole('link', { name: 'Ticket page' });
    expect(ticketLink.className).toContain('event-page-ticket-btn--outlined');
  });

  it('toggles scattered dates when there are more than 6 dates', async () => {
    const base = makeEventDetail();
    const eightRanges = Array.from({ length: 8 }, (_, idx) => ({
      start: `2027-03-${String(idx * 2 + 1).padStart(2, '0')}T20:00:00+01:00`,
    }));
    fetchEventDetailBySlugMock.mockResolvedValue({
      ...base,
      event: {
        ...base.event,
        event_datetime_ranges: eightRanges,
      },
    });

    renderEventPage();

    const toggle = await screen.findByRole('button', { name: 'Show all 8 dates' });
    expect(screen.queryByText('Monday 15 March 2027')).not.toBeInTheDocument();

    fireEvent.click(toggle);
    expect(screen.getByText('Monday 15 March 2027')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Show fewer' })).toBeInTheDocument();
  });

  it('falls back to plain performers list under Line-up when entities is empty', async () => {
    const base = makeEventDetail();
    fetchEventDetailBySlugMock.mockResolvedValue({
      ...base,
      entities: [],
      event: {
        ...base.event,
        performers: ['Alice', 'Bob'],
      },
    });

    renderEventPage();

    expect(await screen.findByRole('heading', { name: 'Line-up', level: 2 })).toBeInTheDocument();
    expect(screen.getByText('Alice')).toBeInTheDocument();
    expect(screen.getByText('Bob')).toBeInTheDocument();
  });

  it('lists performers who have no detailed entity, once each', async () => {
    const base = makeEventDetail();
    fetchEventDetailBySlugMock.mockResolvedValue({
      ...base,
      entities: [{ ...base.entities[0]!, name: 'Alice' }],
      event: { ...base.event, performers: ['alice', 'Bob'] },
    });

    renderEventPage();

    expect(await screen.findByText('Bob')).toBeInTheDocument();
    expect(screen.getAllByText(/^alice$/i)).toHaveLength(1);
  });

  it('renders Program section when lineup_text is provided', async () => {
    const base = makeEventDetail();
    fetchEventDetailBySlugMock.mockResolvedValue({
      ...base,
      event: {
        ...base.event,
        lineup_text: '23:00 Doors open. 00:00 Live modular set.',
      },
    });

    renderEventPage();

    expect(await screen.findByRole('heading', { name: 'Program', level: 2 })).toBeInTheDocument();
    expect(screen.getByText('23:00 Doors open. 00:00 Live modular set.')).toBeInTheDocument();
  });

  it('shows "Event not found" without a retry action on a 404', async () => {
    fetchEventDetailBySlugMock.mockRejectedValue(new ApiError('missing', 404));
    renderEventPage();
    expect(await screen.findByText('Event not found')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull();
  });

  it('keeps the retry action for non-404 load failures', async () => {
    fetchEventDetailBySlugMock.mockRejectedValue(new ApiError('down', 503));
    renderEventPage();
    expect(await screen.findByText('Something went wrong')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument();
  });

  it('says the start time was not found and links to the event page', async () => {
    const base = makeEventDetail();
    fetchEventDetailBySlugMock.mockResolvedValue({
      ...base,
      event: {
        ...base.event,
        event_datetime: '2027-01-02',
        event_datetimes: ['2027-01-02'],
        event_datetime_ranges: [{ start: '2027-01-02', stop: null }],
        start_time_unknown: true,
      },
    });
    renderEventPage();

    expect(await screen.findByText(/couldn't find the start time/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Check the event page' })).toHaveAttribute(
      'href',
      'https://www.paradiso.nl/tickets/midnight',
    );
    expect(screen.queryByText(/\d{2}:\d{2}/)).not.toBeInTheDocument();
  });
});
