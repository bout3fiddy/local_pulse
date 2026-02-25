import { fireEvent, render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import SearchInputField from './SearchInputField';

describe('SearchInputField', () => {
  it('uses normalized ids by context', () => {
    const { unmount } = render(() => (
      <SearchInputField
        context="hero"
        class="hero-search-input"
        placeholder="Search"
        value=""
        onInput={() => undefined}
      />
    ));

    expect(screen.getByLabelText(/search events/i)).toHaveAttribute('id', 'hero-search-input');

    unmount();

    render(() => (
      <SearchInputField
        context="modal"
        class="search-modal-input"
        placeholder="Search"
        value=""
        onInput={() => undefined}
      />
    ));

    expect(screen.getByLabelText(/search events/i)).toHaveAttribute('id', 'landing-search-input');
  });

  it('handles shared keyboard behavior', () => {
    const onSubmit = vi.fn();
    const onEscape = vi.fn();
    render(() => (
      <SearchInputField
        context="results"
        class="search-results-search-input"
        placeholder="Search"
        value="techno"
        onInput={() => undefined}
        onSubmit={onSubmit}
        onEscape={onEscape}
        submitDisabled={false}
      />
    ));

    const input = screen.getByLabelText(/search events/i);
    fireEvent.keyDown(input, { key: 'Enter' });
    fireEvent.keyDown(input, { key: 'Escape' });

    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(onEscape).toHaveBeenCalledTimes(1);
  });
});
