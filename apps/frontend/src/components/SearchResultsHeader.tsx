import type { JSX } from 'solid-js';

interface SearchResultsHeaderProps {
  query: string;
  count: number;
  onClear?: () => void;
}

function SearchResultsHeader(props: SearchResultsHeaderProps): JSX.Element {
  return (
    <div class="search-results-header">
      <p class="search-results-title">
        Results for "{props.query}" — {props.count} events
      </p>
      {props.onClear ? (
        <button type="button" class="search-results-clear" onClick={props.onClear}>
          Clear search
        </button>
      ) : null}
    </div>
  );
}

export default SearchResultsHeader;
