import { fireEvent, render, screen } from '@solidjs/testing-library';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { EventDetail, EventSummary } from '@/types/event';
import FeaturedCarousel from './FeaturedCarousel';

const posterImageMock = vi.hoisted(() => vi.fn());

vi.mock('@/components/PosterImage', () => ({
  default: (props: { event: EventSummary; eager?: boolean }) => {
    posterImageMock(props);
    return <div data-testid={`poster-${props.event.poster_id}`} />;
  },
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

function createEventDetail(posterId: string, title: string): EventDetail {
  return {
    poster: {
      poster_id: posterId,
      file_path: 'posters/poster.jpg',
      status: 'published',
      poster_text: null,
      overall_theme: null,
      visual_style: null,
      atmosphere: null,
      atmosphere_tags: null,
      target_audience: null,
      audience_tags: null,
      website_url: null,
      website_source: null,
      user_provided_urls: null,
      ticketing_url: null,
      vision_status: null,
      vision_completed_at: null,
      enriched_at: null,
      compiled_pulse_script: null,
    },
    event: {
      event_id: posterId,
      title,
      description: null,
      schedule: null,
      event_datetime: null,
      event_datetimes: null,
      location: null,
      performers: null,
      pricing: null,
      event_page_url: null,
      is_recurring: false,
      recurrence_pattern: null,
      is_cancelled: false,
      is_sold_out: false,
      is_postponed: false,
      is_multi_day: false,
      is_series_instance: false,
      series_name: null,
    },
    performers: [],
    venue: null,
    poster_url: '/poster.jpg',
    poster_media: [],
  };
}

describe('FeaturedCarousel', () => {
  beforeEach(() => {
    posterImageMock.mockClear();
  });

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

  it('only eagerly prioritizes the lead featured poster image', () => {
    const events = [
      { ...BASE_EVENT, poster_id: 'event-1', title: 'Event One' },
      { ...BASE_EVENT, poster_id: 'event-2', title: 'Event Two' },
      { ...BASE_EVENT, poster_id: 'event-3', title: 'Event Three' },
    ];

    render(() => (
      <FeaturedCarousel events={events} details={null} onEventClick={() => {}} />
    ));

    expect(posterImageMock).toHaveBeenCalledTimes(3);
    expect(posterImageMock.mock.calls.map(([props]) => props.eager)).toEqual([true, false, false]);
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
    expect(handleClick).toHaveBeenCalledWith(
      events[0],
      expect.objectContaining({
        source: 'featured',
        anchor: expect.objectContaining({ posterId: 'event-1', source: 'featured' }),
      })
    );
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
    expect(handleClick).toHaveBeenCalledWith(
      events[1],
      expect.objectContaining({
        source: 'featured',
        anchor: expect.objectContaining({ posterId: 'event-2', source: 'featured' }),
      })
    );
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
    expect(handleClick).toHaveBeenLastCalledWith(
      events[0],
      expect.objectContaining({
        source: 'featured',
        anchor: expect.objectContaining({ posterId: 'event-1', source: 'featured' }),
      })
    );

    fireEvent.click(cards[1]);
    expect(handleClick).toHaveBeenLastCalledWith(
      events[1],
      expect.objectContaining({
        source: 'featured',
        anchor: expect.objectContaining({ posterId: 'event-2', source: 'featured' }),
      })
    );

    fireEvent.click(cards[2]);
    expect(handleClick).toHaveBeenLastCalledWith(
      events[2],
      expect.objectContaining({
        source: 'featured',
        anchor: expect.objectContaining({ posterId: 'event-3', source: 'featured' }),
      })
    );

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

    expect(handleClick).toHaveBeenCalledWith(
      events[1],
      expect.objectContaining({
        source: 'featured',
        anchor: expect.objectContaining({ posterId: 'event-2', source: 'featured' }),
      })
    );
  });

  it('renders empty state when no events', () => {
    render(() => (
      <FeaturedCarousel events={[]} details={null} onEventClick={() => {}} />
    ));

    expect(screen.getByText('Featured Events')).toBeInTheDocument();
    expect(screen.queryAllByRole('button')).toHaveLength(0);
  });

  it('renders a custom section title when provided', () => {
    render(() => (
      <FeaturedCarousel
        events={[]}
        details={null}
        title="Featured in Amsterdam"
        onEventClick={() => {}}
      />
    ));

    expect(screen.getByText('Featured in Amsterdam')).toBeInTheDocument();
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

  it('reuses cached geometry on click after hover prefetch', () => {
    const events = [
      { ...BASE_EVENT, poster_id: 'event-1', title: 'Event One' },
    ];
    const handleClick = vi.fn();
    const originalGetComputedStyle = window.getComputedStyle;

    try {
      render(() => (
        <FeaturedCarousel events={events} details={null} onEventClick={handleClick} />
      ));

      const firstCard = screen.getByRole('button', { name: /Event One details/i }) as HTMLElement;
      const track = firstCard.parentElement as HTMLElement | null;
      expect(track).toBeTruthy();
      if (!track) {
        throw new Error('Expected featured carousel track');
      }

      const cardRectSpy = vi.fn(() => ({
        top: 24,
        left: 32,
        right: 252,
        bottom: 344,
        width: 220,
        height: 320,
        x: 32,
        y: 24,
        toJSON: () => undefined,
      }) as DOMRect);
      const trackRectSpy = vi.fn(() => ({
        top: 0,
        left: 0,
        right: 1024,
        bottom: 400,
        width: 1024,
        height: 400,
        x: 0,
        y: 0,
        toJSON: () => undefined,
      }) as DOMRect);

      Object.defineProperty(firstCard, 'getBoundingClientRect', {
        configurable: true,
        value: cardRectSpy,
      });
      Object.defineProperty(track, 'getBoundingClientRect', {
        configurable: true,
        value: trackRectSpy,
      });
      Object.defineProperty(track, 'clientWidth', {
        configurable: true,
        value: 1024,
      });
      const getComputedStyleMock = vi.fn((element: Element) => {
        const style = originalGetComputedStyle(element);
        if (element !== firstCard) {
          return style;
        }
        return new Proxy(style, {
          get(target, property) {
            if (property === 'borderTopLeftRadius') return '18px';
            return Reflect.get(target, property);
          },
        }) as CSSStyleDeclaration;
      });
      Object.defineProperty(window, 'getComputedStyle', {
        configurable: true,
        value: getComputedStyleMock,
      });

      fireEvent.pointerEnter(firstCard);

      cardRectSpy.mockClear();
      trackRectSpy.mockClear();
      getComputedStyleMock.mockClear();

      fireEvent.click(firstCard);

      expect(cardRectSpy).not.toHaveBeenCalled();
      expect(trackRectSpy).not.toHaveBeenCalled();
      expect(getComputedStyleMock).not.toHaveBeenCalled();
      expect(handleClick).toHaveBeenCalledWith(
        events[0],
        expect.objectContaining({
          source: 'featured',
          anchor: expect.objectContaining({
            posterId: 'event-1',
            source: 'featured',
            radiusPx: 18,
          }),
        })
      );
    } finally {
      Object.defineProperty(window, 'getComputedStyle', {
        configurable: true,
        value: originalGetComputedStyle,
      });
    }
  });

  it('still measures on first click when no prefetch state exists and scrolls partially visible cards into view', () => {
    const events = [
      { ...BASE_EVENT, poster_id: 'event-1', title: 'Event One' },
    ];
    const handleClick = vi.fn();
    const scrollIntoViewSpy = vi.fn();

    render(() => (
      <FeaturedCarousel events={events} details={null} onEventClick={handleClick} />
    ));

    const firstCard = screen.getByRole('button', { name: /Event One details/i }) as HTMLElement;
    const track = firstCard.parentElement as HTMLElement | null;
    expect(track).toBeTruthy();
    if (!track) {
      throw new Error('Expected featured carousel track');
    }

    Object.defineProperty(firstCard, 'getBoundingClientRect', {
      configurable: true,
      value: () => ({
        top: 24,
        left: -80,
        right: 140,
        bottom: 344,
        width: 220,
        height: 320,
        x: -80,
        y: 24,
        toJSON: () => undefined,
      }) as DOMRect,
    });
    Object.defineProperty(track, 'getBoundingClientRect', {
      configurable: true,
      value: () => ({
        top: 0,
        left: 0,
        right: 240,
        bottom: 400,
        width: 240,
        height: 400,
        x: 0,
        y: 0,
        toJSON: () => undefined,
      }) as DOMRect,
    });
    Object.defineProperty(track, 'clientWidth', {
      configurable: true,
      value: 240,
    });
    Object.defineProperty(firstCard, 'scrollIntoView', {
      configurable: true,
      value: scrollIntoViewSpy,
    });

    fireEvent.click(firstCard);

    expect(scrollIntoViewSpy).toHaveBeenCalledWith({
      behavior: 'smooth',
      inline: 'start',
      block: 'nearest',
    });
    expect(handleClick).not.toHaveBeenCalled();
  });

  it('invalidates cached geometry after carousel scroll before click', () => {
    const events = [
      { ...BASE_EVENT, poster_id: 'event-1', title: 'Event One' },
    ];
    const handleClick = vi.fn();
    const originalGetComputedStyle = window.getComputedStyle;

    try {
      render(() => (
        <FeaturedCarousel events={events} details={null} onEventClick={handleClick} />
      ));

      const firstCard = screen.getByRole('button', { name: /Event One details/i }) as HTMLElement;
      const track = firstCard.parentElement as HTMLElement | null;
      expect(track).toBeTruthy();
      if (!track) {
        throw new Error('Expected featured carousel track');
      }

      const cardRectSpy = vi.fn(() => ({
        top: 24,
        left: 32,
        right: 252,
        bottom: 344,
        width: 220,
        height: 320,
        x: 32,
        y: 24,
        toJSON: () => undefined,
      }) as DOMRect);
      const trackRectSpy = vi.fn(() => ({
        top: 0,
        left: 0,
        right: 1024,
        bottom: 400,
        width: 1024,
        height: 400,
        x: 0,
        y: 0,
        toJSON: () => undefined,
      }) as DOMRect);

      Object.defineProperty(firstCard, 'getBoundingClientRect', {
        configurable: true,
        value: cardRectSpy,
      });
      Object.defineProperty(track, 'getBoundingClientRect', {
        configurable: true,
        value: trackRectSpy,
      });
      Object.defineProperty(track, 'clientWidth', {
        configurable: true,
        value: 1024,
      });
      const getComputedStyleMock = vi.fn((element: Element) => {
        const style = originalGetComputedStyle(element);
        if (element !== firstCard) {
          return style;
        }
        return new Proxy(style, {
          get(target, property) {
            if (property === 'borderTopLeftRadius') return '18px';
            return Reflect.get(target, property);
          },
        }) as CSSStyleDeclaration;
      });
      Object.defineProperty(window, 'getComputedStyle', {
        configurable: true,
        value: getComputedStyleMock,
      });

      fireEvent.pointerEnter(firstCard);

      cardRectSpy.mockClear();
      trackRectSpy.mockClear();
      getComputedStyleMock.mockClear();

      fireEvent.scroll(track);
      fireEvent.click(firstCard);

      expect(cardRectSpy).toHaveBeenCalledTimes(1);
      expect(trackRectSpy).toHaveBeenCalledTimes(1);
      expect(getComputedStyleMock).toHaveBeenCalledTimes(1);
      expect(handleClick).toHaveBeenCalledWith(
        events[0],
        expect.objectContaining({
          source: 'featured',
          anchor: expect.objectContaining({
            posterId: 'event-1',
            source: 'featured',
            radiusPx: 18,
          }),
        })
      );
    } finally {
      Object.defineProperty(window, 'getComputedStyle', {
        configurable: true,
        value: originalGetComputedStyle,
      });
    }
  });

  it('displays updated title from detail when event is edited', () => {
    // Simulates the scenario where an event title was edited in EventExpansion.
    // The EventSummary still has the original title, but the EventDetail
    // (from cache) has the updated title. The card should display the updated title.
    const events = [
      { ...BASE_EVENT, poster_id: 'event-1', title: 'Original Title' },
      { ...BASE_EVENT, poster_id: 'event-2', title: 'Event Two' },
    ];
    const details: Record<string, EventDetail> = {
      'event-1': createEventDetail('event-1', 'Updated Title After Edit'),
    };

    render(() => (
      <FeaturedCarousel
        events={events}
        details={details}
        onEventClick={() => {}}
      />
    ));

    // The card should show the updated title from detail, not the original from EventSummary
    expect(screen.getByRole('button', { name: /Updated Title After Edit details/i })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Original Title details/i })).not.toBeInTheDocument();

    // The h3 title elements should also show the updated title
    const titleElements = screen.getAllByText('Updated Title After Edit');
    expect(titleElements.length).toBeGreaterThan(0);
    expect(screen.queryByText('Original Title')).not.toBeInTheDocument();
  });

  it('falls back to event summary title when detail is not available', () => {
    const events = [
      { ...BASE_EVENT, poster_id: 'event-1', title: 'Summary Title' },
    ];

    render(() => (
      <FeaturedCarousel
        events={events}
        details={null}
        onEventClick={() => {}}
      />
    ));

    expect(screen.getByRole('button', { name: /Summary Title details/i })).toBeInTheDocument();
    expect(screen.getAllByText('Summary Title').length).toBeGreaterThan(0);
  });
});
