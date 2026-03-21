import { render, screen, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import LandingHero from './LandingHero';

const defaultProps = {
  query: '',
  onSearchInput: vi.fn(),
  onSearchSubmit: vi.fn(),
  onSearchClear: vi.fn(),
  searchActive: false,
  submitDisabled: false,
};

describe('LandingHero', () => {
  it('submits search on enter and button click', () => {
    const onSearchSubmit = vi.fn();
    const onSearchInput = vi.fn();
    render(() => (
      <LandingHero
        {...defaultProps}
        onSearchInput={onSearchInput}
        onSearchSubmit={onSearchSubmit}
      />
    ));

    const input = screen.getByLabelText('Search events') as HTMLInputElement;
    fireEvent.input(input, { target: { value: 'techno' } });

    expect(onSearchInput).toHaveBeenCalledWith('techno');

    fireEvent.keyDown(input, { key: 'Enter' });
    expect(onSearchSubmit).toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: /explore/i }));
    expect(onSearchSubmit).toHaveBeenCalledTimes(2);
  });

  it('renders a search icon SVG inside the hero search pill', () => {
    const { container } = render(() => <LandingHero {...defaultProps} />);

    const iconWrapper = container.querySelector('.hero-search-icon');
    expect(iconWrapper).toBeInTheDocument();

    const svg = iconWrapper!.querySelector('svg');
    expect(svg).toBeInTheDocument();
    expect(svg!.getAttribute('viewBox')).toBe('0 0 24 24');
  });

  it('shows "Search" button text when search is active with a query', () => {
    render(() => <LandingHero {...defaultProps} searchActive={true} query="techno" />);
    expect(screen.getByRole('button', { name: /^search$/i })).toBeInTheDocument();
  });

  it('shows "Explore" button text when search is active but query is empty', () => {
    render(() => <LandingHero {...defaultProps} searchActive={true} />);
    expect(screen.getByRole('button', { name: /explore/i })).toBeInTheDocument();
  });

  it('swaps the leading search icon for a clear button when query is present', () => {
    render(() => <LandingHero {...defaultProps} query="techno" />);
    expect(screen.getByRole('button', { name: /clear search/i })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /explore/i })).toBeInTheDocument();
  });

  it('calls onSearchClear when clear button is clicked', () => {
    const onSearchClear = vi.fn();
    render(() => (
      <LandingHero {...defaultProps} query="techno" onSearchClear={onSearchClear} />
    ));

    fireEvent.click(screen.getByRole('button', { name: /clear search/i }));
    expect(onSearchClear).toHaveBeenCalled();
  });
});
