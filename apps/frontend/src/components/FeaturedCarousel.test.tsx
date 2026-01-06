import { fireEvent, render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import type { EventSummary } from '@/types/event';
import FeaturedCarousel from './FeaturedCarousel';

vi.mock('@/components/PosterImage', () => ({
  default: (props: { event: EventSummary }) => (
    <div data-testid={`poster-${props.event.poster_id}`} />
  ),
}));

vi.mock('@/components/PulseScriptRenderer', () => ({
  default: () => <div data-testid="pulse-script" />,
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
  overall_theme: null,
  atmosphere: null,
  atmosphere_tags: null,
  event_type: null,
  poster_url: '/poster.jpg',
  is_recurring: false,
  recurrence_pattern: null,
  is_multi_day: false,
  is_series_instance: false,
  series_name: null,
  is_rejected: false,
  rejection_reason: null,
  rejection_details: null,
};

describe('FeaturedCarousel', () => {
  it('renders all featured events', () => {
    const events = [
      { ...BASE_EVENT, poster_id: 'event-1', title: 'Event One' },
      { ...BASE_EVENT, poster_id: 'event-2', title: 'Event Two' },
      { ...BASE_EVENT, poster_id: 'event-3', title: 'Event Three' },
    ];

    render(() => (
      <FeaturedCarousel events={events} details={null} onEventClick={() => {}} />
    ));

    // Each title appears twice (for marquee effect), check via role buttons
    const cards = screen.getAllByRole('button');
    expect(cards).toHaveLength(3);
    expect(cards[0]).toHaveAttribute('aria-label', 'Event One details');
    expect(cards[1]).toHaveAttribute('aria-label', 'Event Two details');
    expect(cards[2]).toHaveAttribute('aria-label', 'Event Three details');
  });

  it('calls onEventClick when first card is clicked', () => {
    const events = [
      { ...BASE_EVENT, poster_id: 'event-1', title: 'Event One' },
      { ...BASE_EVENT, poster_id: 'event-2', title: 'Event Two' },
    ];
    const handleClick = vi.fn();

    render(() => (
      <FeaturedCarousel events={events} details={null} onEventClick={handleClick} />
    ));

    const firstCard = screen.getByRole('button', { name: /Event One details/i });
    fireEvent.click(firstCard);

    expect(handleClick).toHaveBeenCalledTimes(1);
    expect(handleClick).toHaveBeenCalledWith(events[0]);
  });

  it('calls onEventClick when second card is clicked', () => {
    const events = [
      { ...BASE_EVENT, poster_id: 'event-1', title: 'Event One' },
      { ...BASE_EVENT, poster_id: 'event-2', title: 'Event Two' },
    ];
    const handleClick = vi.fn();

    render(() => (
      <FeaturedCarousel events={events} details={null} onEventClick={handleClick} />
    ));

    const secondCard = screen.getByRole('button', { name: /Event Two details/i });
    fireEvent.click(secondCard);

    expect(handleClick).toHaveBeenCalledTimes(1);
    expect(handleClick).toHaveBeenCalledWith(events[1]);
  });

  it('calls onEventClick when any card is clicked', () => {
    const events = [
      { ...BASE_EVENT, poster_id: 'event-1', title: 'Event One' },
      { ...BASE_EVENT, poster_id: 'event-2', title: 'Event Two' },
      { ...BASE_EVENT, poster_id: 'event-3', title: 'Event Three' },
    ];
    const handleClick = vi.fn();

    render(() => (
      <FeaturedCarousel events={events} details={null} onEventClick={handleClick} />
    ));

    const cards = screen.getAllByRole('button');
    expect(cards).toHaveLength(3);

    fireEvent.click(cards[0]);
    expect(handleClick).toHaveBeenLastCalledWith(events[0]);

    fireEvent.click(cards[1]);
    expect(handleClick).toHaveBeenLastCalledWith(events[1]);

    fireEvent.click(cards[2]);
    expect(handleClick).toHaveBeenLastCalledWith(events[2]);

    expect(handleClick).toHaveBeenCalledTimes(3);
  });

  it('handles keyboard activation on cards', () => {
    const events = [
      { ...BASE_EVENT, poster_id: 'event-1', title: 'Event One' },
      { ...BASE_EVENT, poster_id: 'event-2', title: 'Event Two' },
    ];
    const handleClick = vi.fn();

    render(() => (
      <FeaturedCarousel events={events} details={null} onEventClick={handleClick} />
    ));

    const secondCard = screen.getByRole('button', { name: /Event Two details/i });
    fireEvent.keyDown(secondCard, { key: 'Enter' });

    expect(handleClick).toHaveBeenCalledWith(events[1]);
  });

  it('renders empty state when no events', () => {
    render(() => (
      <FeaturedCarousel events={[]} details={null} onEventClick={() => {}} />
    ));

    expect(screen.getByText('Featured Events')).toBeInTheDocument();
    expect(screen.queryAllByRole('button')).toHaveLength(0);
  });

  it('prefetches on hover', () => {
    const events = [
      { ...BASE_EVENT, poster_id: 'event-1', title: 'Event One' },
      { ...BASE_EVENT, poster_id: 'event-2', title: 'Event Two' },
    ];
    const handleHover = vi.fn();

    render(() => (
      <FeaturedCarousel
        events={events}
        details={null}
        onEventClick={() => {}}
        onEventHover={handleHover}
      />
    ));

    const firstCard = screen.getByRole('button', { name: /Event One details/i });
    fireEvent.pointerEnter(firstCard);

    expect(handleHover).toHaveBeenCalledWith(events[0]);
  });
});
