import type { JSX } from 'solid-js';

interface SearchResultsHeaderProps {
  query: string;
  count: number;
}

function SearchResultsHeader(props: SearchResultsHeaderProps): JSX.Element {
  return (
    <div class="search-results-header">
      <p class="search-results-title">
        Results for "{props.query}" — {props.count} events
      </p>
    </div>
  );
}

export default SearchResultsHeader;
