import { render, screen, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import EventFilterTabs, { PAST_EVENTS_TAB, type EventTypeTab } from './EventFilterTabs';

describe('EventFilterTabs', () => {
  it('renders All tab by default', () => {
    const onTabChange = vi.fn();
    render(() => (
      <EventFilterTabs activeTab="all" onTabChange={onTabChange} />
    ));

    expect(screen.getByRole('tab', { name: /all/i })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /past events/i })).toBeInTheDocument();
  });

  it('does not render My Likes tab when showLikesTab is false', () => {
    const onTabChange = vi.fn();
    render(() => (
      <EventFilterTabs activeTab="all" onTabChange={onTabChange} showLikesTab={false} />
    ));

    expect(screen.getByRole('tab', { name: /all/i })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /past events/i })).toBeInTheDocument();
    expect(screen.queryByRole('tab', { name: /my likes/i })).toBeNull();
  });

  it('renders both tabs when showLikesTab is true', () => {
    const onTabChange = vi.fn();
    render(() => (
      <EventFilterTabs activeTab="all" onTabChange={onTabChange} showLikesTab />
    ));

    expect(screen.getByRole('tab', { name: /all/i })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /past events/i })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /my likes/i })).toBeInTheDocument();
  });

  it('renders Today and Weekend tabs when search time-intent tabs are enabled', () => {
    const onTabChange = vi.fn();
    const onSearchTimeIntentChange = vi.fn();
    render(() => (
      <EventFilterTabs
        activeTab="all"
        onTabChange={onTabChange}
        showTimeIntentTabs
        searchTimeIntent={null}
        onSearchTimeIntentChange={onSearchTimeIntentChange}
      />
    ));

    expect(screen.getByRole('tab', { name: /today/i })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /weekend/i })).toBeInTheDocument();
  });

  it('marks "All" tab as active when activeTab is "all"', () => {
    const onTabChange = vi.fn();
    render(() => (
      <EventFilterTabs activeTab="all" onTabChange={onTabChange} showLikesTab />
    ));

    const allTab = screen.getByRole('tab', { name: /all/i });
    const pastTab = screen.getByRole('tab', { name: /past events/i });
    const likesTab = screen.getByRole('tab', { name: /my likes/i });

    expect(allTab).toHaveAttribute('aria-selected', 'true');
    expect(pastTab).toHaveAttribute('aria-selected', 'false');
    expect(likesTab).toHaveAttribute('aria-selected', 'false');
    expect(allTab.className).toContain('event-filter-tab--active');
    expect(pastTab.className).not.toContain('event-filter-tab--active');
    expect(likesTab.className).not.toContain('event-filter-tab--active');
  });

  it('marks "All" tab inactive when a search time intent is active', () => {
    const onTabChange = vi.fn();
    const onSearchTimeIntentChange = vi.fn();
    render(() => (
      <EventFilterTabs
        activeTab="all"
        onTabChange={onTabChange}
        showTimeIntentTabs
        searchTimeIntent="weekend"
        onSearchTimeIntentChange={onSearchTimeIntentChange}
      />
    ));

    const allTab = screen.getByRole('tab', { name: /all/i });
    const weekendTab = screen.getByRole('tab', { name: /weekend/i });

    expect(allTab).toHaveAttribute('aria-selected', 'false');
    expect(weekendTab).toHaveAttribute('aria-selected', 'true');
  });

  it('marks "My Likes" tab as active when activeTab is "likes"', () => {
    const onTabChange = vi.fn();
    render(() => (
      <EventFilterTabs activeTab="likes" onTabChange={onTabChange} showLikesTab />
    ));

    const allTab = screen.getByRole('tab', { name: /all/i });
    const pastTab = screen.getByRole('tab', { name: /past events/i });
    const likesTab = screen.getByRole('tab', { name: /my likes/i });

    expect(allTab).toHaveAttribute('aria-selected', 'false');
    expect(pastTab).toHaveAttribute('aria-selected', 'false');
    expect(likesTab).toHaveAttribute('aria-selected', 'true');
    expect(allTab.className).not.toContain('event-filter-tab--active');
    expect(pastTab.className).not.toContain('event-filter-tab--active');
    expect(likesTab.className).toContain('event-filter-tab--active');
  });

  it('calls onTabChange with "all" when clicking All tab', () => {
    const onTabChange = vi.fn();
    render(() => (
      <EventFilterTabs activeTab="likes" onTabChange={onTabChange} showLikesTab />
    ));

    const allTab = screen.getByRole('tab', { name: /all/i });
    fireEvent.click(allTab);

    expect(onTabChange).toHaveBeenCalledTimes(1);
    expect(onTabChange).toHaveBeenCalledWith('all');
  });

  it('clears active time intent when clicking All tab', () => {
    const onTabChange = vi.fn();
    const onSearchTimeIntentChange = vi.fn();
    render(() => (
      <EventFilterTabs
        activeTab="all"
        onTabChange={onTabChange}
        showTimeIntentTabs
        searchTimeIntent="today"
        onSearchTimeIntentChange={onSearchTimeIntentChange}
      />
    ));

    fireEvent.click(screen.getByRole('tab', { name: /all/i }));

    expect(onTabChange).toHaveBeenCalledWith('all');
    expect(onSearchTimeIntentChange).toHaveBeenCalledWith(null);
  });

  it('calls onTabChange with "past" when clicking Past Events tab', () => {
    const onTabChange = vi.fn();
    render(() => (
      <EventFilterTabs activeTab="all" onTabChange={onTabChange} showLikesTab />
    ));

    const pastTab = screen.getByRole('tab', { name: /past events/i });
    fireEvent.click(pastTab);

    expect(onTabChange).toHaveBeenCalledTimes(1);
    expect(onTabChange).toHaveBeenCalledWith(PAST_EVENTS_TAB);
  });

  it('calls onSearchTimeIntentChange when clicking Weekend tab', () => {
    const onTabChange = vi.fn();
    const onSearchTimeIntentChange = vi.fn();
    render(() => (
      <EventFilterTabs
        activeTab="all"
        onTabChange={onTabChange}
        showTimeIntentTabs
        searchTimeIntent={null}
        onSearchTimeIntentChange={onSearchTimeIntentChange}
      />
    ));

    fireEvent.click(screen.getByRole('tab', { name: /weekend/i }));
    expect(onSearchTimeIntentChange).toHaveBeenCalledTimes(1);
    expect(onSearchTimeIntentChange).toHaveBeenCalledWith('weekend');
  });

  it('hides time-intent tabs when no onSearchTimeIntentChange handler is provided', () => {
    const onTabChange = vi.fn();
    render(() => (
      <EventFilterTabs
        activeTab="all"
        onTabChange={onTabChange}
        showTimeIntentTabs
        searchTimeIntent={null}
      />
    ));

    expect(screen.queryByRole('tab', { name: /today/i })).toBeNull();
    expect(screen.queryByRole('tab', { name: /weekend/i })).toBeNull();
  });

  it('calls onTabChange with "likes" when clicking My Likes tab', () => {
    const onTabChange = vi.fn();
    render(() => (
      <EventFilterTabs activeTab="all" onTabChange={onTabChange} showLikesTab />
    ));

    const likesTab = screen.getByRole('tab', { name: /my likes/i });
    fireEvent.click(likesTab);

    expect(onTabChange).toHaveBeenCalledTimes(1);
    expect(onTabChange).toHaveBeenCalledWith('likes');
  });

  it('marks "Past Events" tab as active when activeTab is "past"', () => {
    const onTabChange = vi.fn();
    render(() => (
      <EventFilterTabs activeTab={PAST_EVENTS_TAB} onTabChange={onTabChange} showLikesTab />
    ));

    const allTab = screen.getByRole('tab', { name: /all/i });
    const pastTab = screen.getByRole('tab', { name: /past events/i });

    expect(allTab).toHaveAttribute('aria-selected', 'false');
    expect(pastTab).toHaveAttribute('aria-selected', 'true');
    expect(allTab.className).not.toContain('event-filter-tab--active');
    expect(pastTab.className).toContain('event-filter-tab--active');
  });

  it('renders heart icon in My Likes tab', () => {
    const onTabChange = vi.fn();
    render(() => (
      <EventFilterTabs activeTab="all" onTabChange={onTabChange} showLikesTab />
    ));

    const likesTab = screen.getByRole('tab', { name: /my likes/i });
    const heartIcon = likesTab.querySelector('svg');

    expect(heartIcon).toBeInTheDocument();
    // Uses currentColor to match button text (transitions to white when active)
    expect(heartIcon).toHaveAttribute('fill', 'currentColor');
  });

  it('has correct tablist role on container', () => {
    const onTabChange = vi.fn();
    render(() => (
      <EventFilterTabs activeTab="all" onTabChange={onTabChange} />
    ));

    expect(screen.getByRole('tablist')).toBeInTheDocument();
    expect(screen.getByRole('tablist')).toHaveAttribute('aria-label', 'Event filters');
  });

  describe('Event Type Tabs', () => {
    const eventTypeTabs: EventTypeTab[] = [
      { type: 'dj_set', label: 'DJ Set' },
      { type: 'concert', label: 'Concert' },
    ];

    it('renders event type tabs when provided', () => {
      const onTabChange = vi.fn();
      render(() => (
        <EventFilterTabs
          activeTab="all"
          onTabChange={onTabChange}
          eventTypeTabs={eventTypeTabs}
        />
      ));

      expect(screen.getByRole('tab', { name: 'DJ Set' })).toBeInTheDocument();
      expect(screen.getByRole('tab', { name: 'Concert' })).toBeInTheDocument();
    });

    it('marks event type tab as active when selected', () => {
      const onTabChange = vi.fn();
      render(() => (
        <EventFilterTabs
          activeTab="dj_set"
          onTabChange={onTabChange}
          eventTypeTabs={eventTypeTabs}
        />
      ));

      const allTab = screen.getByRole('tab', { name: /all/i });
      const djSetTab = screen.getByRole('tab', { name: 'DJ Set' });

      expect(allTab).toHaveAttribute('aria-selected', 'false');
      expect(djSetTab).toHaveAttribute('aria-selected', 'true');
      expect(djSetTab.className).toContain('event-filter-tab--active');
    });

    it('calls onTabChange with event type when clicking event type tab', () => {
      const onTabChange = vi.fn();
      render(() => (
        <EventFilterTabs
          activeTab="all"
          onTabChange={onTabChange}
          eventTypeTabs={eventTypeTabs}
        />
      ));

      const concertTab = screen.getByRole('tab', { name: 'Concert' });
      fireEvent.click(concertTab);

      expect(onTabChange).toHaveBeenCalledTimes(1);
      expect(onTabChange).toHaveBeenCalledWith('concert');
    });

    it('renders both likes tab and event type tabs when both provided', () => {
      const onTabChange = vi.fn();
      render(() => (
        <EventFilterTabs
          activeTab="all"
          onTabChange={onTabChange}
          showLikesTab
          eventTypeTabs={eventTypeTabs}
        />
      ));

      expect(screen.getByRole('tab', { name: /all/i })).toBeInTheDocument();
      expect(screen.getByRole('tab', { name: /my likes/i })).toBeInTheDocument();
      expect(screen.getByRole('tab', { name: 'DJ Set' })).toBeInTheDocument();
      expect(screen.getByRole('tab', { name: 'Concert' })).toBeInTheDocument();
    });

    it('does not render event type tabs when empty array provided', () => {
      const onTabChange = vi.fn();
    render(() => (
      <EventFilterTabs
        activeTab="all"
        onTabChange={onTabChange}
        eventTypeTabs={[]}
      />
    ));

    const tabs = screen.getAllByRole('tab');
    expect(tabs).toHaveLength(2); // "All" + "Past Events"
  });
  });

  it('positions the indicator using layout offsets', () => {
    const onTabChange = vi.fn();
    const rafCallbacks: FrameRequestCallback[] = [];
    const rafSpy = vi
      .spyOn(window, 'requestAnimationFrame')
      .mockImplementation((cb) => {
        rafCallbacks.push(cb);
        return rafCallbacks.length;
      });

    render(() => (
      <EventFilterTabs
        activeTab="workshop"
        onTabChange={onTabChange}
        eventTypeTabs={[
          { type: 'talk', label: 'Talk' },
          { type: 'food', label: 'Food Pop Up' },
          { type: 'workshop', label: 'Workshop' },
        ]}
      />
    ));

    const container = screen.getByRole('tablist');
    const workshopTab = screen.getByRole('tab', { name: 'Workshop' });
    const indicator = container.querySelector('.event-filter-indicator') as HTMLElement;

    Object.defineProperty(workshopTab, 'offsetLeft', { value: 240, configurable: true });
    Object.defineProperty(workshopTab, 'offsetWidth', { value: 120, configurable: true });

    const scrollIntoView = vi.fn();
    workshopTab.scrollIntoView = scrollIntoView;

    vi.spyOn(container, 'getBoundingClientRect').mockReturnValue({
      left: 0,
      right: 200,
      top: 0,
      bottom: 40,
      width: 200,
      height: 40,
      x: 0,
      y: 0,
      toJSON: () => {},
    } as DOMRect);
    vi.spyOn(workshopTab, 'getBoundingClientRect').mockReturnValue({
      left: 220,
      right: 340,
      top: 0,
      bottom: 40,
      width: 120,
      height: 40,
      x: 220,
      y: 0,
      toJSON: () => {},
    } as DOMRect);

    rafCallbacks.splice(0).forEach((cb) => cb(0));

    expect(indicator.style.transform).toBe('translateX(240px)');
    expect(indicator.style.width).toBe('120px');
    // scrollIntoView should NOT be called on initial mount - only on tab change
    expect(scrollIntoView).not.toHaveBeenCalled();

    rafSpy.mockRestore();
  });
});
