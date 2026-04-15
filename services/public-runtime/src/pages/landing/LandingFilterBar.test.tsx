import { render, screen, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import LandingFilterBar from './LandingFilterBar';

const baseSearch = {
  query: '',
  active: false,
  submitDisabled: false,
  onInput: vi.fn(),
  onSubmit: vi.fn(),
  onClear: vi.fn(),
};

const baseProps = {
  search: baseSearch,
  activeTab: 'all' as const,
  onTabChange: vi.fn(),
  eventTypeTabs: [],
  isAuthenticated: false,
  searchCount: undefined,
  searchView: false,
  city: null,
  cityOptions: [],
  onCityChange: vi.fn(),
  cityDisabled: false,
};

describe('LandingFilterBar', () => {
  it('submits search on Enter and button click', () => {
    const onSubmit = vi.fn();
    const onInput = vi.fn();
    render(() => (
      <LandingFilterBar
        {...baseProps}
        search={{ ...baseSearch, onInput, onSubmit }}
      />
    ));

    const input = screen.getByLabelText('Search events') as HTMLInputElement;
    fireEvent.input(input, { target: { value: 'techno' } });
    expect(onInput).toHaveBeenCalledWith('techno');

    fireEvent.keyDown(input, { key: 'Enter' });
    expect(onSubmit).toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: /explore/i }));
    expect(onSubmit).toHaveBeenCalledTimes(2);
  });

  it('swaps the leading search icon for a clear button when query is present', () => {
    const onClear = vi.fn();
    render(() => (
      <LandingFilterBar
        {...baseProps}
        search={{ ...baseSearch, query: 'techno', onClear }}
      />
    ));

    const clearBtn = screen.getByRole('button', { name: /clear search/i });
    expect(clearBtn).toBeInTheDocument();

    fireEvent.click(clearBtn);
    expect(onClear).toHaveBeenCalled();
  });

  it('shows "Search" button text when search is active with a query', () => {
    render(() => (
      <LandingFilterBar
        {...baseProps}
        search={{ ...baseSearch, active: true, query: 'techno' }}
      />
    ));
    expect(screen.getByRole('button', { name: /^search$/i })).toBeInTheDocument();
  });

  it('renders filter tabs with My Likes only when authenticated', () => {
    const { unmount } = render(() => <LandingFilterBar {...baseProps} />);
    expect(screen.getByRole('tablist')).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /all/i })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /past events/i })).toBeInTheDocument();
    expect(screen.queryByRole('tab', { name: /my likes/i })).toBeNull();
    unmount();

    render(() => <LandingFilterBar {...baseProps} isAuthenticated />);
    expect(screen.getByRole('tab', { name: /my likes/i })).toBeInTheDocument();
  });

  it('renders event type tabs and invokes onTabChange when clicked', () => {
    const onTabChange = vi.fn();
    render(() => (
      <LandingFilterBar
        {...baseProps}
        onTabChange={onTabChange}
        eventTypeTabs={[
          { type: 'dj_set', label: 'DJ Set' },
          { type: 'concert', label: 'Concert' },
        ]}
      />
    ));

    const djTab = screen.getByRole('tab', { name: 'DJ Set' });
    expect(djTab).toBeInTheDocument();
    fireEvent.click(djTab);
    expect(onTabChange).toHaveBeenCalledWith('dj_set');
  });

  it('passes city dropdown props to the filter tabs only in search view', () => {
    const onCityChange = vi.fn();
    render(() => (
      <LandingFilterBar
        {...baseProps}
        searchView
        city="Amsterdam"
        cityOptions={['Amsterdam', 'Rotterdam']}
        onCityChange={onCityChange}
      />
    ));

    expect(screen.getByRole('tab', { name: /amsterdam/i })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /rotterdam/i })).toBeInTheDocument();
  });
});
