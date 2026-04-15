import { batch, createMemo } from 'solid-js';
import type { Component } from 'solid-js';
import FilterChipTrack, { type FilterChipTrackItem } from './FilterChipTrack';
import { formatEventType } from '@/utils/event';

export const PAST_EVENTS_TAB = 'past';
export const WEEKEND_TAB = 'weekend';
export type FilterTab = 'all' | 'likes' | typeof PAST_EVENTS_TAB | typeof WEEKEND_TAB | string;

export interface EventTypeTab {
  type: string;
  label: string;
}

interface EventFilterTabsProps {
  activeTab: FilterTab;
  onTabChange: (tab: FilterTab) => void;
  eventTypeTabs?: EventTypeTab[];
  showLikesTab?: boolean;
  searchCount?: number;
  city?: string | null;
  cityOptions?: string[];
  onCityChange?: (city: string | null) => void;
  cityDisabled?: boolean;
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
  const isActive = (tab: FilterTab) => props.activeTab === tab;

  const layoutDependency = createMemo(() => {
    const eventTypes = (props.eventTypeTabs ?? []).map((tab) => tab.type).join('|');
    return [
      props.showLikesTab ? 'likes' : 'no-likes',
      eventTypes,
      props.city ?? '__no-city__',
      (props.cityOptions ?? []).join('|'),
    ].join(':');
  });

  const items = createMemo<FilterChipTrackItem[]>(() => {
    // Capture reactive city props so click handlers use stable values
    const cityChangeHandler = props.onCityChange;
    const currentTab = props.activeTab;

    /** Switch to an event tab; clear city only when leaving a city tab */
    const selectTab = (tab: FilterTab) => {
      if (currentTab.startsWith('city:') && cityChangeHandler) {
        batch(() => {
          cityChangeHandler(null);
          props.onTabChange(tab);
        });
      } else {
        props.onTabChange(tab);
      }
    };

    /** Switch to a city tab and set city filter */
    const selectCity = (cityName: string) => {
      batch(() => {
        cityChangeHandler?.(cityName);
        props.onTabChange(`city:${cityName}`);
      });
    };

    const next: FilterChipTrackItem[] = [
      {
        key: 'all',
        label: 'All',
        active: isActive('all'),
        role: 'tab',
        ariaSelected: isActive('all'),
        onClick: () => selectTab('all'),
      },
    ];

    // City tabs (after ALL, before event-type tabs)
    for (const cityName of props.cityOptions ?? []) {
      const cityKey = `city:${cityName}`;
      next.push({
        key: cityKey,
        label: cityName,
        active: isActive(cityKey),
        role: 'tab',
        ariaSelected: isActive(cityKey),
        onClick: () => selectCity(cityName),
      });
    }

    // Event type tabs (Music, Workshops, Community, etc.)
    const eventTypeTabs = props.eventTypeTabs ?? [];
    for (const eventTypeTab of eventTypeTabs) {
      next.push({
        key: eventTypeTab.type,
        label: eventTypeTab.label,
        active: isActive(eventTypeTab.type),
        role: 'tab',
        ariaSelected: isActive(eventTypeTab.type),
        onClick: () => selectTab(eventTypeTab.type),
      });
    }

    // Overflow chip: if activeTab is a non-special string that didn't make it
    // into the top-N event-type tabs, surface it as an extra active chip so
    // deep-links (e.g. `?tab=storytelling`) always show a selected chip.
    const isSpecialTab =
      currentTab === 'all' ||
      currentTab === 'likes' ||
      currentTab === PAST_EVENTS_TAB ||
      currentTab === WEEKEND_TAB ||
      currentTab.startsWith('city:');
    const isInEventTypeTabs = eventTypeTabs.some((t) => t.type === currentTab);
    if (!isSpecialTab && !isInEventTypeTabs) {
      next.push({
        key: currentTab,
        label: formatEventType(currentTab) ?? currentTab,
        active: true,
        role: 'tab',
        ariaSelected: true,
        onClick: () => selectTab(currentTab),
      });
    }

    next.push(
      {
        key: PAST_EVENTS_TAB,
        label: 'Past Events',
        active: isActive(PAST_EVENTS_TAB),
        role: 'tab',
        ariaSelected: isActive(PAST_EVENTS_TAB),
        class: 'event-filter-tab--muted',
        onClick: () => selectTab(PAST_EVENTS_TAB),
      },
      {
        key: WEEKEND_TAB,
        label: 'Weekends',
        active: isActive(WEEKEND_TAB),
        role: 'tab',
        ariaSelected: isActive(WEEKEND_TAB),
        class: 'event-filter-tab--muted',
        onClick: () => selectTab(WEEKEND_TAB),
      }
    );

    if (props.showLikesTab) {
      next.push({
        key: 'likes',
        label: (
          <>
            <span>My Likes</span>
            <HeartIcon />
          </>
        ),
        active: isActive('likes'),
        role: 'tab',
        ariaSelected: isActive('likes'),
        onClick: () => selectTab('likes'),
      });
    }

    return next;
  });

  return (
    <FilterChipTrack
      items={items()}
      variant="event-filter"
      showIndicator
      layoutDependency={layoutDependency}
      role="tablist"
      ariaLabel="Event filters"
      prefixLabel={props.searchCount !== undefined ? `${props.searchCount} event${props.searchCount !== 1 ? 's' : ''}` : undefined}
    />
  );
};

export default EventFilterTabs;
