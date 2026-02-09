import { onMount, type JSX } from 'solid-js';
import { SearchIcon, XIcon } from '@/components/icons';
import { SEARCH_PLACEHOLDER } from '@/pages/landing/searchConstants';

interface SearchResultsSearchBarProps {
  query: string;
  onInput: (value: string) => void;
  onSubmit: () => void;
  onCancel: () => void;
  submitDisabled: boolean;
  autoFocus?: boolean;
}

function SearchResultsSearchBar(props: SearchResultsSearchBarProps): JSX.Element {
  let inputEl: HTMLInputElement | undefined;

  const focusAndSelect = () => {
    if (props.autoFocus === false) return;
    if (!inputEl) return;
    inputEl.focus();
    inputEl.select();
  };

  onMount(() => {
    if (props.autoFocus === false) return;
    if (typeof queueMicrotask === 'function') {
      queueMicrotask(() => focusAndSelect());
      return;
    }
    setTimeout(() => focusAndSelect(), 0);
  });

  const handleSubmit = (event: Event) => {
    event.preventDefault();
    if (props.submitDisabled) return;
    props.onSubmit();
  };

  return (
    <form class="search-results-search-row" onSubmit={handleSubmit}>
      <div class="search-results-search-pill">
        <label class="sr-only" for="search-results-input">
          Search events
        </label>
        <input
          id="search-results-input"
          ref={inputEl}
          type="search"
          class="search-results-search-input"
          placeholder={SEARCH_PLACEHOLDER}
          value={props.query}
          onInput={(event) => props.onInput(event.currentTarget.value)}
          onKeyDown={(event) => {
            if (event.key === 'Escape') {
              props.onCancel();
            }
          }}
          autocomplete="off"
          spellcheck={false}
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
          <span class="search-results-search-divider" aria-hidden="true" />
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
