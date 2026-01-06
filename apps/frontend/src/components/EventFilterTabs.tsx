import { For, Show } from 'solid-js';
import type { Component } from 'solid-js';

export type FilterTab = 'all' | 'likes' | string;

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

function HeartIcon() {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      fill="var(--color-accent-red)"
      viewBox="0 0 24 24"
      stroke-width={1.5}
      stroke="var(--color-accent-red)"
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

  return (
    <div class="event-filter-tabs" role="tablist" aria-label="Event filters">
      <button
        type="button"
        role="tab"
        aria-selected={isActive('all')}
        class={`event-filter-tab ${isActive('all') ? 'event-filter-tab--active' : ''}`}
        onClick={() => props.onTabChange('all')}
      >
        All
      </button>
      <Show when={props.showLikesTab}>
        <button
          type="button"
          role="tab"
          aria-selected={isActive('likes')}
          class={`event-filter-tab ${isActive('likes') ? 'event-filter-tab--active' : ''}`}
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
              type="button"
              role="tab"
              aria-selected={isActive(eventTypeTab.type)}
              class={`event-filter-tab ${isActive(eventTypeTab.type) ? 'event-filter-tab--active' : ''}`}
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
