import { render, screen, fireEvent, waitFor } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import SearchResultsSearchBar from './SearchResultsSearchBar';

describe('SearchResultsSearchBar', () => {
  it('renders input and submit button', () => {
    render(() => (
      <SearchResultsSearchBar
        query="jazz"
        onInput={vi.fn()}
        onSubmit={vi.fn()}
        onCancel={vi.fn()}
        submitDisabled={false}
      />
    ));

    expect(screen.getByLabelText(/search events/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /cancel search/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /submit search/i })).toBeInTheDocument();
    expect(document.querySelector('.search-results-search-divider')).not.toBeInTheDocument();
  });

  it('calls onInput when typing', () => {
    const onInput = vi.fn();
    render(() => (
      <SearchResultsSearchBar
        query=""
        onInput={onInput}
        onSubmit={vi.fn()}
        onCancel={vi.fn()}
        submitDisabled={true}
      />
    ));

    const input = screen.getByLabelText(/search events/i) as HTMLInputElement;
    fireEvent.input(input, { target: { value: 'techno' } });
    expect(onInput).toHaveBeenCalledWith('techno');
  });

  it('submits when enabled', () => {
    const onSubmit = vi.fn();
    render(() => (
      <SearchResultsSearchBar
        query="house"
        onInput={vi.fn()}
        onSubmit={onSubmit}
        onCancel={vi.fn()}
        submitDisabled={false}
      />
    ));

    fireEvent.submit(screen.getByRole('button', { name: /submit search/i }).closest('form')!);
    expect(onSubmit).toHaveBeenCalledTimes(1);
  });

  it('does not submit when disabled', () => {
    const onSubmit = vi.fn();
    render(() => (
      <SearchResultsSearchBar
        query="h"
        onInput={vi.fn()}
        onSubmit={onSubmit}
        onCancel={vi.fn()}
        submitDisabled={true}
      />
    ));

    fireEvent.submit(screen.getByRole('button', { name: /submit search/i }).closest('form')!);
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it('does not auto-focus input on mount by default', async () => {
    render(() => (
      <SearchResultsSearchBar
        query="design"
        onInput={vi.fn()}
        onSubmit={vi.fn()}
        onCancel={vi.fn()}
        submitDisabled={false}
      />
    ));

    await waitFor(() => {
      const input = screen.getByLabelText(/search events/i) as HTMLInputElement;
      expect(document.activeElement).not.toBe(input);
    });
  });

  it('focuses input when autoFocus is explicitly enabled', async () => {
    render(() => (
      <SearchResultsSearchBar
        query="design"
        onInput={vi.fn()}
        onSubmit={vi.fn()}
        onCancel={vi.fn()}
        submitDisabled={false}
        autoFocus
      />
    ));

    await waitFor(() => {
      const input = screen.getByLabelText(/search events/i) as HTMLInputElement;
      expect(document.activeElement).toBe(input);
    });
  });

  it('calls onCancel when cancel is clicked', () => {
    const onCancel = vi.fn();
    render(() => (
      <SearchResultsSearchBar
        query="festival"
        onInput={vi.fn()}
        onSubmit={vi.fn()}
        onCancel={onCancel}
        submitDisabled={false}
      />
    ));

    fireEvent.click(screen.getByRole('button', { name: /cancel search/i }));
    expect(onCancel).toHaveBeenCalledTimes(1);
  });
});
