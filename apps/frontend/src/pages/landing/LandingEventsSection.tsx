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

interface LandingEventsSectionSearchModel {
  active: boolean;
  view: boolean;
  loading: boolean;
  animating: boolean;
  query: string;
  inputValue: string;
  submitDisabled: boolean;
  count: number;
  errorMessage: string | null;
  emptyMessage?: string;
  onInput?: (value: string) => void;
  onSubmit?: () => void;
  onClear?: () => void;
  timeIntent?: SearchTimeIntent | null;
  onTimeIntentChange?: (intent: SearchTimeIntent | null) => void;
  city?: string | null;
  cityOptions?: string[];
  onCityChange?: (city: string | null) => void;
}

interface LandingEventsSectionProps {
  events: EventSummary[];
  gridLoading: boolean;
  baselineErrorMessage: string | null;
  showEmptyState: boolean;
  search: LandingEventsSectionSearchModel;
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
  const search = () => props.search;

  const renderFilterTabs = () => (
    <Show when={props.activeTab && props.onTabChange}>
      <EventFilterTabs
        activeTab={props.activeTab!}
        onTabChange={props.onTabChange!}
        eventTypeTabs={props.eventTypeTabs}
        showLikesTab={props.isAuthenticated}
        showTimeIntentTabs={search().active && !!search().onTimeIntentChange}
        searchTimeIntent={search().timeIntent ?? null}
        onSearchTimeIntentChange={search().onTimeIntentChange}
      />
    </Show>
  );

  return (
    <section id="events" class="landing-events">
      <div
        class="landing-events-inner"
        classList={{ 'landing-events-inner--search': search().view }}
      >
        <Show when={!search().view}>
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
        <Show when={search().active}>
          <div class="search-results-toolbar">
            <Show when={search().onInput && search().onSubmit && search().onClear}>
              <SearchResultsSearchBar
                query={search().inputValue}
                onInput={search().onInput!}
                onSubmit={search().onSubmit!}
                onCancel={search().onClear!}
                submitDisabled={search().submitDisabled}
                autoFocus={false}
              />
            </Show>
            <Show
              when={
                search().onTimeIntentChange &&
                search().onCityChange &&
                search().cityOptions &&
                (search().cityOptions?.length ?? 0) > 0
              }
            >
              <SearchIntentChips
                timeIntent={search().timeIntent ?? null}
                onTimeIntentChange={search().onTimeIntentChange!}
                city={search().city ?? null}
                cityOptions={search().cityOptions ?? []}
                onCityChange={search().onCityChange!}
                showTimeIntents={false}
                disabled={search().loading}
              />
            </Show>
            <Show when={search().query}>
              <SearchResultsHeader
                query={search().query}
                count={search().count}
              />
            </Show>
            {renderFilterTabs()}
          </div>
        </Show>
        <Show when={search().active && search().errorMessage}>
          <SearchMessage message={search().errorMessage ?? 'Search failed.'} />
        </Show>
        <Show
          when={!search().active && props.baselineErrorMessage}
          fallback={(
            <Show
              when={!props.showEmptyState}
              fallback={
                search().active && search().emptyMessage ? (
                  <SearchMessage
                    message={search().emptyMessage ?? ''}
                    loading={search().loading}
                  />
                ) : (
                  <EmptyState message={search().emptyMessage} />
                )
              }
            >
              <EventGallery
                events={props.events}
                loading={props.gridLoading}
                skeletonCount={props.skeletonCount}
                onEventClick={props.onEventClick}
                onEventHover={props.onEventHover}
                overlayLoading={search().active && search().loading}
                animate={search().animating}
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
