import { For, Show, createSignal, createEffect, onMount, onCleanup } from 'solid-js';
import type { Component } from 'solid-js';

export const PAST_EVENTS_TAB = 'past';
export type FilterTab = 'all' | 'likes' | typeof PAST_EVENTS_TAB | string;

export interface EventTypeTab {
  type: string;
  label: string;
}

interface EventFilterTabsProps {
  activeTab: FilterTab;
  onTabChange: (tab: FilterTab) => void;
  eventTypeTabs?: EventTypeTab[];
  showLikesTab?: boolean;
}

interface IndicatorPosition {
  left: number;
  width: number;
}

function HeartIcon() {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      fill="currentColor"
      viewBox="0 0 24 24"
      stroke-width={1.5}
      stroke="currentColor"
      class="size-4"
    >
      <path
        stroke-linecap="round"
        stroke-linejoin="round"
        d="M21 8.25c0-2.485-2.099-4.5-4.688-4.5-1.935 0-3.597 1.126-4.312 2.733-.715-1.607-2.377-2.733-4.313-2.733C5.1 3.75 3 5.765 3 8.25c0 7.22 9 12 9 12s9-4.78 9-12Z"
      />
    </svg>
  );
}

const EventFilterTabs: Component<EventFilterTabsProps> = (props) => {
  let containerRef: HTMLDivElement | undefined;
  const buttonRefs = new Map<FilterTab, HTMLButtonElement>();
  let rafId: number | null = null;

  const [indicatorPos, setIndicatorPos] = createSignal<IndicatorPosition>({ left: 0, width: 0 });
  const [isReady, setIsReady] = createSignal(false);

  const isActive = (tab: FilterTab) => props.activeTab === tab;

  const updateIndicator = () => {
    const activeButton = buttonRefs.get(props.activeTab);
    if (!activeButton || !containerRef) return;

    setIndicatorPos({
      left: activeButton.offsetLeft,
      width: activeButton.offsetWidth,
    });
  };

  const scrollActiveTabIntoView = () => {
    const activeButton = buttonRefs.get(props.activeTab);
    if (!activeButton || !containerRef) return;

    const containerRect = containerRef.getBoundingClientRect();
    const buttonRect = activeButton.getBoundingClientRect();
    if (buttonRect.left < containerRect.left || buttonRect.right > containerRect.right) {
      activeButton.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' });
    }
  };

  const scheduleIndicatorUpdate = () => {
    if (rafId !== null) {
      cancelAnimationFrame(rafId);
    }
    rafId = requestAnimationFrame(() => {
      rafId = null;
      updateIndicator();
    });
  };

  onMount(() => {
    // Initial position without animation
    scheduleIndicatorUpdate();
    // Enable animations after first render
    requestAnimationFrame(() => setIsReady(true));

    const handleResize = () => scheduleIndicatorUpdate();
    const handleScroll = () => scheduleIndicatorUpdate();

    window.addEventListener('resize', handleResize);
    containerRef?.addEventListener('scroll', handleScroll, { passive: true });

    onCleanup(() => {
      window.removeEventListener('resize', handleResize);
      containerRef?.removeEventListener('scroll', handleScroll);
      if (rafId !== null) {
        cancelAnimationFrame(rafId);
      }
    });
  });

  // Track activeTab changes - scroll into view only on tab change
  createEffect((prevTab: FilterTab | undefined) => {
    const currentTab = props.activeTab;
    scheduleIndicatorUpdate();
    // Only scroll into view when tab actually changes (user clicked a new tab)
    if (prevTab !== undefined && prevTab !== currentTab) {
      scrollActiveTabIntoView();
    }
    return currentTab;
  });

  // Track layout changes that affect indicator position (no scrolling)
  createEffect(() => {
    props.eventTypeTabs;
    props.showLikesTab;
    scheduleIndicatorUpdate();
  });

  const setButtonRef = (tab: FilterTab) => (el: HTMLButtonElement) => {
    buttonRefs.set(tab, el);
  };

  return (
    <div
      ref={containerRef}
      class="event-filter-tabs"
      role="tablist"
      aria-label="Event filters"
    >
      {/* Sliding indicator */}
      <div
        class="event-filter-indicator"
        classList={{ 'event-filter-indicator--ready': isReady() }}
        style={{
          transform: `translateX(${indicatorPos().left}px)`,
          width: `${indicatorPos().width}px`,
        }}
      />

      <button
        ref={setButtonRef('all')}
        type="button"
        role="tab"
        aria-selected={isActive('all')}
        class="event-filter-tab"
        classList={{ 'event-filter-tab--active': isActive('all') }}
        onClick={() => props.onTabChange('all')}
      >
        All
      </button>
      <button
        ref={setButtonRef(PAST_EVENTS_TAB)}
        type="button"
        role="tab"
        aria-selected={isActive(PAST_EVENTS_TAB)}
        class="event-filter-tab"
        classList={{ 'event-filter-tab--active': isActive(PAST_EVENTS_TAB) }}
        onClick={() => props.onTabChange(PAST_EVENTS_TAB)}
      >
        Past Events
      </button>
      <Show when={props.showLikesTab}>
        <button
          ref={setButtonRef('likes')}
          type="button"
          role="tab"
          aria-selected={isActive('likes')}
          class="event-filter-tab"
          classList={{ 'event-filter-tab--active': isActive('likes') }}
          onClick={() => props.onTabChange('likes')}
        >
          <span>My Likes</span>
          <HeartIcon />
        </button>
      </Show>
      <Show when={props.eventTypeTabs && props.eventTypeTabs.length > 0}>
        <For each={props.eventTypeTabs}>
          {(eventTypeTab) => (
            <button
              ref={setButtonRef(eventTypeTab.type)}
              type="button"
              role="tab"
              aria-selected={isActive(eventTypeTab.type)}
              class="event-filter-tab"
              classList={{ 'event-filter-tab--active': isActive(eventTypeTab.type) }}
              onClick={() => props.onTabChange(eventTypeTab.type)}
            >
              {eventTypeTab.label}
            </button>
          )}
        </For>
      </Show>
    </div>
  );
};

export default EventFilterTabs;
