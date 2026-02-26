import { fireEvent, render, screen, waitFor } from '@solidjs/testing-library';
import { afterEach, describe, expect, it, vi } from 'vitest';
import AutocompleteInput from './AutocompleteInput';

describe('AutocompleteInput', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('debounces and selects the first suggestion on Enter', async () => {
    vi.useFakeTimers();
    const fetchSuggestions = vi.fn().mockResolvedValue([
      { value: 'Club X', title: 'Club X', subtitle: 'Berlin' },
    ]);
    const onValueChange = vi.fn();
    const onSelectSuggestion = vi.fn();

    render(() => (
      <AutocompleteInput
        value=""
        fetchSuggestions={fetchSuggestions}
        onValueChange={onValueChange}
        onSelectSuggestion={onSelectSuggestion}
      />
    ));

    const input = screen.getByRole('textbox');
    fireEvent.focus(input);
    fireEvent.input(input, { target: { value: 'club' } });

    vi.runAllTimers();

    await waitFor(() => {
      expect(fetchSuggestions).toHaveBeenCalledWith('club');
    });

    await waitFor(() => {
      expect(screen.getByText('Club X')).toBeInTheDocument();
    });

    fireEvent.keyDown(input, { key: 'Enter' });

    await waitFor(() => {
      expect(onSelectSuggestion).toHaveBeenCalledWith(
        expect.objectContaining({ value: 'Club X' })
      );
    });
    expect(onValueChange).toHaveBeenCalledWith('Club X');
  });

  it('closes the menu on escape and outside clicks', async () => {
    vi.useFakeTimers();
    const fetchSuggestions = vi.fn().mockResolvedValue([]);
    const onValueChange = vi.fn();

    render(() => (
      <AutocompleteInput
        value=""
        fetchSuggestions={fetchSuggestions}
        onValueChange={onValueChange}
      />
    ));

    const input = screen.getByRole('textbox');
    fireEvent.focus(input);
    fireEvent.input(input, { target: { value: 'venue' } });
    vi.runAllTimers();

    await waitFor(() => {
      expect(screen.getByText('No matches found')).toBeInTheDocument();
    });

    fireEvent.keyDown(input, { key: 'Escape' });

    await waitFor(() => {
      expect(screen.queryByRole('listbox')).not.toBeInTheDocument();
    });

    fireEvent.focus(input);
    fireEvent.input(input, { target: { value: 'venue' } });
    vi.runAllTimers();

    await waitFor(() => {
      expect(screen.getByRole('listbox')).toBeInTheDocument();
    });

    fireEvent.mouseDown(document.body);

    await waitFor(() => {
      expect(screen.queryByRole('listbox')).not.toBeInTheDocument();
    });
  });
});
