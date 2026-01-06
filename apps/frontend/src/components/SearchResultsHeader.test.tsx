import { render, screen, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import SearchResultsHeader from './SearchResultsHeader';

describe('SearchResultsHeader', () => {
  it('renders query and count', () => {
    render(() => <SearchResultsHeader query="jazz" count={12} />);

    expect(screen.getByText(/Results for "jazz"/i)).toBeInTheDocument();
    expect(screen.getByText(/12 events/i)).toBeInTheDocument();
  });

  it('calls onClear when provided', () => {
    const onClear = vi.fn();
    render(() => (
      <SearchResultsHeader query="techno" count={3} onClear={onClear} />
    ));

    fireEvent.click(screen.getByRole('button', { name: /clear search/i }));
    expect(onClear).toHaveBeenCalledTimes(1);
  });
});
