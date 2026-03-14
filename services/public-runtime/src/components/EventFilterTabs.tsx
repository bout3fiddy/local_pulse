import { createMemo } from 'solid-js';
import type { Component } from 'solid-js';
import FilterChipTrack, { type FilterChipTrackItem } from './FilterChipTrack';
import type { SearchTimeIntent } from './SearchIntentChips';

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
  showTimeIntentTabs?: boolean;
  searchTimeIntent?: SearchTimeIntent | null;
  onSearchTimeIntentChange?: (intent: SearchTimeIntent | null) => void;
  searchCount?: number;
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
  const canToggleTimeIntent = () => props.showTimeIntentTabs && !!props.onSearchTimeIntentChange;
  const isActive = (tab: FilterTab) => props.activeTab === tab;
  const isAllActive = () =>
    isActive('all') && (!canToggleTimeIntent() || !props.searchTimeIntent);
  const toggleTimeIntent = (intent: SearchTimeIntent) => {
    const onSearchTimeIntentChange = props.onSearchTimeIntentChange;
    if (!onSearchTimeIntentChange) return;
    onSearchTimeIntentChange(props.searchTimeIntent === intent ? null : intent);
  };
  const layoutDependency = createMemo(() => {
    const eventTypes = (props.eventTypeTabs ?? []).map((tab) => tab.type).join('|');
    return [
      props.showLikesTab ? 'likes' : 'no-likes',
      props.showTimeIntentTabs ? 'time-intents' : 'no-time-intents',
      props.searchTimeIntent ?? 'time:none',
      eventTypes,
    ].join(':');
  });

  const items = createMemo<FilterChipTrackItem[]>(() => {
    const next: FilterChipTrackItem[] = [
      {
        key: 'all',
        label: 'All',
        active: isAllActive(),
        role: 'tab',
        ariaSelected: isAllActive(),
        onClick: () => {
          props.onTabChange('all');
          props.onSearchTimeIntentChange?.(null);
        },
      },
    ];

    // Event type tabs first (Music, Workshops, Community, etc.)
    for (const eventTypeTab of props.eventTypeTabs ?? []) {
      next.push({
        key: eventTypeTab.type,
        label: eventTypeTab.label,
        active: isActive(eventTypeTab.type),
        role: 'tab',
        ariaSelected: isActive(eventTypeTab.type),
        onClick: () => props.onTabChange(eventTypeTab.type),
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
        onClick: () => props.onTabChange(PAST_EVENTS_TAB),
      }
    );

    if (canToggleTimeIntent()) {
      next.push(
        {
          key: 'weekend',
          label: 'This weekend',
          active: props.searchTimeIntent === 'weekend',
          role: 'tab',
          ariaSelected: props.searchTimeIntent === 'weekend',
          class: 'event-filter-tab--muted',
          onClick: () => toggleTimeIntent('weekend'),
        }
      );
    }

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
        onClick: () => props.onTabChange('likes'),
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
