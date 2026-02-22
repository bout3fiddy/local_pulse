import { Show } from 'solid-js';
import type { Component } from 'solid-js';
import { EmptyState, ErrorState } from '@/components/PosterGrid';
import SearchResultsSearchBar from '@/components/SearchResultsSearchBar';
import SearchResultsHeader from '@/components/SearchResultsHeader';
import EventFilterTabs, { type FilterTab, type EventTypeTab } from '@/components/EventFilterTabs';
import EventGallery from '@/components/EventGallery';
import SearchIntentChips, { type SearchTimeIntent } from '@/components/SearchIntentChips';
import type { EventSummary } from '@/types/event';
import type { ExpansionOpenOptions } from '@/types/expansion';

interface LandingEventsSectionProps {
  events: EventSummary[];
  gridLoading: boolean;
  baselineErrorMessage: string | null;
  searchErrorMessage: string | null;
  showEmptyState: boolean;
  searchActive: boolean;
  searchView: boolean;
  searchLoading: boolean;
  searchAnimating: boolean;
  searchQuery?: string;
  searchInputValue?: string;
  searchSubmitDisabled?: boolean;
  onSearchInput?: (value: string) => void;
  onSearchSubmit?: () => void;
  searchCount?: number;
  onClearSearch?: () => void;
  searchTimeIntent?: SearchTimeIntent | null;
  onSearchTimeIntentChange?: (intent: SearchTimeIntent | null) => void;
  searchCity?: string | null;
  searchCityOptions?: string[];
  onSearchCityChange?: (city: string | null) => void;
  emptyMessage?: string;
  skeletonCount: number;
  onEventClick: (event: EventSummary, options?: ExpansionOpenOptions) => void;
  onEventHover?: (event: EventSummary) => void;
  onRetry: () => void;
  isAuthenticated?: boolean;
  activeTab?: FilterTab;
  onTabChange?: (tab: FilterTab) => void;
  eventTypeTabs?: EventTypeTab[];
  activePosterId?: string | null;
  cityContextLabel?: string | null;
}

const SearchMessage: Component<{ message: string; loading?: boolean }> = (props) => (
  <div class="search-message">
    <p>{props.message}</p>
    <Show when={props.loading}>
      <div class="mt-6 flex justify-center" aria-hidden="true">
        <span class="search-grid-overlay-bar" />
      </div>
    </Show>
  </div>
);

const LandingEventsSection: Component<LandingEventsSectionProps> = (props) => {
  const renderFilterTabs = () => (
    <Show when={props.activeTab && props.onTabChange}>
      <EventFilterTabs
        activeTab={props.activeTab!}
        onTabChange={props.onTabChange!}
        eventTypeTabs={props.eventTypeTabs}
        showLikesTab={props.isAuthenticated}
        showTimeIntentTabs={props.searchActive}
        searchTimeIntent={props.searchTimeIntent ?? null}
        onSearchTimeIntentChange={props.onSearchTimeIntentChange}
      />
    </Show>
  );

  return (
    <section id="events" class="landing-events">
      <div
        class="landing-events-inner"
        classList={{ 'landing-events-inner--search': props.searchView }}
      >
        <Show when={!props.searchView}>
          <header class="events-section-header">
            <h2 class="events-section-title">
              {props.cityContextLabel
                ? `Browse Events in ${props.cityContextLabel}`
                : 'Browse Events'}
            </h2>
            <p class="events-section-subtitle">
              {props.cityContextLabel
                ? `Fresh picks and upcoming happenings around ${props.cityContextLabel}`
                : "Pick a vibe and discover what's happening near you"}
            </p>
            {renderFilterTabs()}
          </header>
        </Show>
        <Show when={props.searchActive}>
          <div class="search-results-toolbar">
            <Show when={props.onSearchInput && props.onSearchSubmit && props.onClearSearch}>
              <SearchResultsSearchBar
                query={props.searchInputValue ?? props.searchQuery ?? ''}
                onInput={props.onSearchInput!}
                onSubmit={props.onSearchSubmit!}
                onCancel={props.onClearSearch!}
                submitDisabled={props.searchSubmitDisabled ?? false}
                autoFocus={false}
              />
            </Show>
            <Show
              when={
                props.onSearchTimeIntentChange &&
                props.onSearchCityChange &&
                props.searchCityOptions &&
                props.searchCityOptions.length > 0
              }
            >
              <SearchIntentChips
                timeIntent={props.searchTimeIntent ?? null}
                onTimeIntentChange={props.onSearchTimeIntentChange!}
                city={props.searchCity ?? null}
                cityOptions={props.searchCityOptions ?? []}
                onCityChange={props.onSearchCityChange!}
                showTimeIntents={false}
                disabled={props.searchLoading}
              />
            </Show>
            <Show when={props.searchQuery}>
              <SearchResultsHeader
                query={props.searchQuery ?? ''}
                count={props.searchCount ?? 0}
              />
            </Show>
            {renderFilterTabs()}
          </div>
        </Show>
        <Show when={props.searchActive && props.searchErrorMessage}>
          <SearchMessage message={props.searchErrorMessage ?? 'Search failed.'} />
        </Show>
        <Show
          when={!props.searchActive && props.baselineErrorMessage}
          fallback={(
            <Show
              when={!props.showEmptyState}
              fallback={
                props.searchActive && props.emptyMessage ? (
                  <SearchMessage message={props.emptyMessage} loading={props.searchLoading} />
                ) : (
                  <EmptyState message={props.emptyMessage} />
                )
              }
            >
              <EventGallery
                events={props.events}
                loading={props.gridLoading}
                skeletonCount={props.skeletonCount}
                onEventClick={props.onEventClick}
                onEventHover={props.onEventHover}
                overlayLoading={props.searchActive && props.searchLoading}
                animate={props.searchAnimating}
                activePosterId={props.activePosterId}
              />
            </Show>
          )}
        >
          <ErrorState
            error={props.baselineErrorMessage ?? 'Failed to load events'}
            onRetry={props.onRetry}
          />
        </Show>
      </div>
    </section>
  );
};

export default LandingEventsSection;
