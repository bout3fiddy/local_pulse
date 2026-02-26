import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import SearchResultsHeader from './SearchResultsHeader';

describe('SearchResultsHeader', () => {
  it('renders query and count', () => {
    render(() => <SearchResultsHeader query="jazz" count={12} />);

    expect(screen.getByText(/Results for "jazz"/i)).toBeInTheDocument();
    expect(screen.getByText(/12 events/i)).toBeInTheDocument();
  });
});
