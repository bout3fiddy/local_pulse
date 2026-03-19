import type { JSX } from 'solid-js';
import { SearchIcon, XIcon } from '@/components/icons';
import { useMobile } from '@/hooks/useMobile';
import { SEARCH_PLACEHOLDER, SEARCH_PLACEHOLDER_MOBILE } from '@/pages/landing/searchConstants';
import SearchInputField from '@/components/ui/SearchInputField';

interface SearchResultsSearchBarProps {
  query: string;
  onInput: (value: string) => void;
  onSubmit: () => void;
  onCancel: () => void;
  submitDisabled: boolean;
  autoFocus?: boolean;
}

function SearchResultsSearchBar(props: SearchResultsSearchBarProps): JSX.Element {
  const isMobile = useMobile();
  const placeholder = () => isMobile() ? SEARCH_PLACEHOLDER_MOBILE : SEARCH_PLACEHOLDER;

  const handleSubmit = (event: Event) => {
    event.preventDefault();
    if (props.submitDisabled) return;
    props.onSubmit();
  };

  return (
    <form class="search-results-search-row" onSubmit={handleSubmit}>
      <div class="search-results-search-pill">
        <SearchInputField
          context="results"
          class="search-results-search-input"
          placeholder={placeholder()}
          value={props.query}
          onInput={props.onInput}
          onSubmit={props.onSubmit}
          onEscape={props.onCancel}
          submitDisabled={props.submitDisabled}
          autoFocus={props.autoFocus === true}
          selectOnFocus={false}
        />
        <div class="search-results-search-actions">
          <button
            type="button"
            class="search-results-search-cancel"
            onClick={(event) => {
              event.preventDefault();
              props.onCancel();
            }}
            aria-label="Cancel search"
          >
            <XIcon class="search-results-search-cancel-icon" />
          </button>
          <button
            type="submit"
            class="search-results-search-submit"
            disabled={props.submitDisabled}
            aria-label="Submit search"
          >
            <SearchIcon class="search-results-search-submit-icon" />
          </button>
        </div>
      </div>
    </form>
  );
}

export default SearchResultsSearchBar;
