import { fireEvent, render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import type { EventSummary } from '@/types/event';
import PosterCard from './PosterCard';

vi.mock('@/components/PosterImage', () => ({
  default: () => <div data-testid="poster-image" />,
}));

const EVENT: EventSummary = {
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

describe('PosterCard', () => {
  it('prefetches on pointer enter', () => {
    const handleHover = vi.fn();

    render(() => (
      <PosterCard event={EVENT} onHover={handleHover} />
    ));

    const card = screen.getByRole('button', { name: /test event details/i });
    fireEvent.pointerEnter(card);

    expect(handleHover).toHaveBeenCalledWith(EVENT);
  });

  it('invokes click handler on click', () => {
    const onClick = vi.fn();

    render(() => <PosterCard event={EVENT} onClick={onClick} />);

    const card = screen.getByRole('button', { name: /test event details/i });
    fireEvent.click(card);

    expect(onClick).toHaveBeenCalledWith(
      EVENT,
      expect.objectContaining({ anchorEl: expect.any(HTMLElement) })
    );
  });

  it('handles keyboard activation', () => {
    const onClick = vi.fn();

    render(() => <PosterCard event={EVENT} onClick={onClick} />);

    const card = screen.getByRole('button', { name: /test event details/i });
    fireEvent.keyDown(card, { key: 'Enter' });

    expect(onClick).toHaveBeenCalledWith(
      EVENT,
      expect.objectContaining({ anchorEl: expect.any(HTMLElement) })
    );
  });

  it('can hide the card while the expansion overlay is active', () => {
    render(() => <PosterCard event={EVENT} hidden />);

    const card = screen.getByRole('button', { name: /test event details/i });
    expect(card).toHaveClass('poster-card--hidden');
  });

  it('strips trailing venue from title and keeps location in metadata row', () => {
    const eventWithVenueInTitle: EventSummary = {
      ...EVENT,
      title: 'Utrecht Blues Festival at TivoliVredenburg',
      venue_name: 'TivoliVredenburg',
      venue_city: 'Utrecht',
    };

    render(() => <PosterCard event={eventWithVenueInTitle} />);

    expect(screen.queryByText('Utrecht Blues Festival at TivoliVredenburg')).not.toBeInTheDocument();
    expect(screen.getByText('Utrecht Blues Festival')).toBeInTheDocument();
    expect(screen.getByText('TivoliVredenburg')).toBeInTheDocument();
  });

  it('renders venue name in the card footer', () => {
    const eventWithDistinctVenue: EventSummary = {
      ...EVENT,
      title: 'Utrecht Blues Festival',
      venue_name: 'TivoliVredenburg',
      venue_city: 'Utrecht',
    };

    const { container } = render(() => <PosterCard event={eventWithDistinctVenue} />);

    expect(container.querySelector('.poster-card-venue')).toBeInTheDocument();
    expect(screen.getByText('TivoliVredenburg')).toBeInTheDocument();
  });

  it('renders only venue name without city in the card footer', () => {
    const eventWithLocation: EventSummary = {
      ...EVENT,
      title: 'Radio Winter',
      venue_name: 'NAR',
      venue_city: 'Utrecht',
    };

    const { container } = render(() => <PosterCard event={eventWithLocation} />);
    const venue = container.querySelector('.poster-card-venue');

    expect(venue).toBeInTheDocument();
    expect(venue).toHaveTextContent('NAR');
    // City is no longer shown on the card — only venue name
    expect(venue).not.toHaveTextContent('Utrecht');
  });

  it('does not strip title when trailing segment does not match venue', () => {
    const eventWithNonVenueAtSegment: EventSummary = {
      ...EVENT,
      title: 'Party at Dawn',
      venue_name: 'TivoliVredenburg',
      venue_city: 'Utrecht',
    };

    render(() => <PosterCard event={eventWithNonVenueAtSegment} />);

    expect(screen.getByText('Party at Dawn')).toBeInTheDocument();
  });

  it('applies two-line title clamp class for poster card titles', () => {
    const longTitleEvent: EventSummary = {
      ...EVENT,
      title: "Kid Congo & The Pink Monkeybirds at DB's",
      venue_name: "DB's",
      venue_city: 'Utrecht',
    };

    const { container } = render(() => <PosterCard event={longTitleEvent} />);
    const titleLink = container.querySelector('.poster-card-title-link');

    expect(titleLink).toHaveClass('poster-card-title-link--clamped');
  });

  it('renders accent bar between image and footer', () => {
    const { container } = render(() => <PosterCard event={EVENT} />);
    const accent = container.querySelector('.poster-card-accent');

    expect(accent).toBeInTheDocument();
  });

  it('renders event type as plain text in footer info', () => {
    const eventWithType: EventSummary = {
      ...EVENT,
      event_type: 'concert',
    };

    const { container } = render(() => <PosterCard event={eventWithType} />);
    const typeEl = container.querySelector('.poster-card-type');

    expect(typeEl).toBeInTheDocument();
    expect(typeEl).toHaveTextContent('Concert');
  });

  it('does not render event type when absent', () => {
    const { container } = render(() => <PosterCard event={EVENT} />);
    const typeEl = container.querySelector('.poster-card-type');

    expect(typeEl).not.toBeInTheDocument();
  });

  it('does not render venue when absent', () => {
    const { container } = render(() => <PosterCard event={EVENT} />);
    const venue = container.querySelector('.poster-card-venue');

    expect(venue).not.toBeInTheDocument();
  });

  it('renders footer with row layout containing info section', () => {
    const eventWithDetails: EventSummary = {
      ...EVENT,
      title: 'Jazz Night',
      venue_name: 'Blue Note',
      event_type: 'concert',
    };

    const { container } = render(() => <PosterCard event={eventWithDetails} />);
    const footer = container.querySelector('.poster-card-footer');
    const info = container.querySelector('.poster-card-info');

    expect(footer).toBeInTheDocument();
    expect(info).toBeInTheDocument();
    expect(info?.querySelector('.poster-card-title')).toBeInTheDocument();
    expect(info?.querySelector('.poster-card-venue')).toBeInTheDocument();
    expect(info?.querySelector('.poster-card-type')).toBeInTheDocument();
  });
});
