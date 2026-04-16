import { Show, type Component } from 'solid-js';
import { SearchIcon, XIcon } from '@/components/icons';
import EventFilterTabs, { type EventTypeTab, type FilterTab } from '@/components/EventFilterTabs';
import SearchInputField from '@/components/ui/SearchInputField';
import { useMobile } from '@/design-system/hooks/useMobile';
import { SEARCH_PLACEHOLDER, SEARCH_PLACEHOLDER_MOBILE } from './searchConstants';

export interface LandingFilterBarSearchModel {
  query: string;
  active: boolean;
  submitDisabled: boolean;
  onInput: (value: string) => void;
  onSubmit: () => void;
  onClear: () => void;
}

interface LandingFilterBarProps {
  search: LandingFilterBarSearchModel;

  activeTab: FilterTab;
  onTabChange: (tab: FilterTab) => void;
  eventTypeTabs?: EventTypeTab[];
  isAuthenticated?: boolean;
  searchCount?: number;

  searchView: boolean;
  city?: string | null;
  cityOptions?: string[];
  onCityChange?: (city: string | null) => void;
  cityDisabled?: boolean;
}

const LandingFilterBar: Component<LandingFilterBarProps> = (props) => {
  const isMobile = useMobile();
  const placeholder = () => (isMobile() ? SEARCH_PLACEHOLDER_MOBILE : SEARCH_PLACEHOLDER);

  const handleSubmit = (e: Event) => {
    e.preventDefault();
    props.search.onSubmit();
  };

  return (
    <div class="landing-filter-bar">
      <div class="landing-filter-bar-inner">
        <form class="hero-search-row" onSubmit={handleSubmit}>
          <div class="hero-search-pill">
            <Show
              when={props.search.query.length > 0}
              fallback={
                <span class="hero-search-icon" aria-hidden="true">
                  <SearchIcon />
                </span>
              }
            >
              <button
                type="button"
                class="hero-search-icon"
                onClick={(event) => {
                  event.preventDefault();
                  props.search.onClear();
                }}
                aria-label="Clear search"
              >
                <XIcon />
              </button>
            </Show>
            <SearchInputField
              context="hero"
              value={props.search.query}
              class="hero-search-input"
              placeholder={placeholder()}
              onInput={props.search.onInput}
              onSubmit={props.search.onSubmit}
            />
            <button
              type="submit"
              class="hero-btn-explore"
              disabled={props.search.submitDisabled}
            >
              {props.search.active && props.search.query.length > 0 ? 'Search' : 'Explore'}
            </button>
          </div>
        </form>
        <EventFilterTabs
          activeTab={props.activeTab}
          onTabChange={props.onTabChange}
          eventTypeTabs={props.eventTypeTabs}
          showLikesTab={props.isAuthenticated}
          searchCount={props.searchCount}
          city={props.searchView ? (props.city ?? null) : undefined}
          cityOptions={props.searchView ? (props.cityOptions ?? []) : undefined}
          onCityChange={props.searchView ? props.onCityChange : undefined}
          cityDisabled={props.searchView ? props.cityDisabled : undefined}
        />
      </div>
    </div>
  );
};

export default LandingFilterBar;
