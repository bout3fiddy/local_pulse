export type SearchFieldContext = 'hero' | 'modal' | 'results';

const SEARCH_FIELD_ID_MAP: Record<SearchFieldContext, string> = {
  hero: 'hero-search-input',
  modal: 'landing-search-input',
  results: 'search-results-input',
};

export const SEARCH_FIELD_LABEL = 'Search events';

export function getSearchFieldId(context: SearchFieldContext): string {
  return SEARCH_FIELD_ID_MAP[context];
}
