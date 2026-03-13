import { fireEvent, render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import CityPicker from './CityPicker';

const OPTIONS = [
  { city: 'Amsterdam', slug: 'amsterdam', count: 4 },
  { city: 'Berlin', slug: 'berlin', count: 2 },
  { city: 'Rotterdam', slug: 'rotterdam', count: 1 },
];

describe('CityPicker', () => {
  it('renders with placeholder when no city is active', () => {
    render(() => (
      <CityPicker
        options={OPTIONS}
        activeCitySlug={null}
        onSelectCity={() => undefined}
      />
    ));

    expect(screen.getByText('All cities')).toBeInTheDocument();
    expect(screen.getByTestId('city-picker')).toBeInTheDocument();
  });

  it('shows active city name when a city is selected', () => {
    render(() => (
      <CityPicker
        options={OPTIONS}
        activeCitySlug="berlin"
        onSelectCity={() => undefined}
      />
    ));

    expect(screen.getByText('Berlin')).toBeInTheDocument();
  });

  it('opens dropdown on trigger click and shows options', () => {
    render(() => (
      <CityPicker
        options={OPTIONS}
        activeCitySlug={null}
        onSelectCity={() => undefined}
      />
    ));

    fireEvent.click(screen.getByRole('combobox'));
    expect(screen.getByTestId('city-picker-dropdown')).toBeInTheDocument();
    expect(screen.getByTestId('city-picker-option-amsterdam')).toBeInTheDocument();
    expect(screen.getByTestId('city-picker-option-berlin')).toBeInTheDocument();
    expect(screen.getByTestId('city-picker-option-rotterdam')).toBeInTheDocument();
  });

  it('filters options when typing in search input', async () => {
    render(() => (
      <CityPicker
        options={OPTIONS}
        activeCitySlug={null}
        onSelectCity={() => undefined}
      />
    ));

    // Open the picker
    fireEvent.click(screen.getByRole('combobox'));
    const input = screen.getByTestId('city-picker-input');

    // Type "ber" to filter
    fireEvent.input(input, { target: { value: 'ber' } });

    expect(screen.getByTestId('city-picker-option-berlin')).toBeInTheDocument();
    expect(screen.queryByTestId('city-picker-option-amsterdam')).not.toBeInTheDocument();
    expect(screen.queryByTestId('city-picker-option-rotterdam')).not.toBeInTheDocument();
  });

  it('shows empty message when no cities match the search', () => {
    render(() => (
      <CityPicker
        options={OPTIONS}
        activeCitySlug={null}
        onSelectCity={() => undefined}
      />
    ));

    fireEvent.click(screen.getByRole('combobox'));
    const input = screen.getByTestId('city-picker-input');
    fireEvent.input(input, { target: { value: 'zzzzz' } });

    expect(screen.getByText('No cities match your search')).toBeInTheDocument();
  });

  it('calls onSelectCity when an option is clicked', () => {
    const onSelectCity = vi.fn();

    render(() => (
      <CityPicker
        options={OPTIONS}
        activeCitySlug={null}
        onSelectCity={onSelectCity}
      />
    ));

    fireEvent.click(screen.getByRole('combobox'));
    fireEvent.click(screen.getByTestId('city-picker-option-amsterdam'));

    expect(onSelectCity).toHaveBeenCalledWith('amsterdam');
  });

  it('closes dropdown after selecting an option', () => {
    render(() => (
      <CityPicker
        options={OPTIONS}
        activeCitySlug={null}
        onSelectCity={() => undefined}
      />
    ));

    fireEvent.click(screen.getByRole('combobox'));
    expect(screen.getByTestId('city-picker-dropdown')).toBeInTheDocument();

    fireEvent.click(screen.getByTestId('city-picker-option-berlin'));
    expect(screen.queryByTestId('city-picker-dropdown')).not.toBeInTheDocument();
  });

  it('shows clear button when a city is active and clears on click', () => {
    const onSelectCity = vi.fn();

    render(() => (
      <CityPicker
        options={OPTIONS}
        activeCitySlug="amsterdam"
        onSelectCity={onSelectCity}
      />
    ));

    const clearButton = screen.getByTestId('city-picker-clear');
    expect(clearButton).toBeInTheDocument();

    fireEvent.click(clearButton);
    expect(onSelectCity).toHaveBeenCalledWith(null);
  });

  it('marks the active city option with the active class', () => {
    render(() => (
      <CityPicker
        options={OPTIONS}
        activeCitySlug="amsterdam"
        onSelectCity={() => undefined}
      />
    ));

    fireEvent.click(screen.getByRole('combobox'));
    expect(screen.getByTestId('city-picker-option-amsterdam')).toHaveClass(
      'city-picker-option--active'
    );
  });

  it('shows each option count', () => {
    render(() => (
      <CityPicker
        options={OPTIONS}
        activeCitySlug={null}
        onSelectCity={() => undefined}
      />
    ));

    fireEvent.click(screen.getByRole('combobox'));
    const amsterdamOption = screen.getByTestId('city-picker-option-amsterdam');
    expect(amsterdamOption).toHaveTextContent('4');
  });

  it('navigates options with arrow keys and selects with Enter', () => {
    const onSelectCity = vi.fn();

    render(() => (
      <CityPicker
        options={OPTIONS}
        activeCitySlug={null}
        onSelectCity={onSelectCity}
      />
    ));

    // Open and get the input
    fireEvent.click(screen.getByRole('combobox'));
    const input = screen.getByTestId('city-picker-input');

    // Arrow down to first option
    fireEvent.keyDown(input, { key: 'ArrowDown' });
    expect(screen.getByTestId('city-picker-option-amsterdam')).toHaveClass(
      'city-picker-option--highlighted'
    );

    // Arrow down to second option
    fireEvent.keyDown(input, { key: 'ArrowDown' });
    expect(screen.getByTestId('city-picker-option-berlin')).toHaveClass(
      'city-picker-option--highlighted'
    );

    // Select with Enter
    fireEvent.keyDown(input, { key: 'Enter' });
    expect(onSelectCity).toHaveBeenCalledWith('berlin');
  });

  it('closes dropdown on Escape key', () => {
    render(() => (
      <CityPicker
        options={OPTIONS}
        activeCitySlug={null}
        onSelectCity={() => undefined}
      />
    ));

    fireEvent.click(screen.getByRole('combobox'));
    expect(screen.getByTestId('city-picker-dropdown')).toBeInTheDocument();

    const input = screen.getByTestId('city-picker-input');
    fireEvent.keyDown(input, { key: 'Escape' });
    expect(screen.queryByTestId('city-picker-dropdown')).not.toBeInTheDocument();
  });

  it('wraps highlight index around when navigating past the last option', () => {
    render(() => (
      <CityPicker
        options={OPTIONS}
        activeCitySlug={null}
        onSelectCity={() => undefined}
      />
    ));

    fireEvent.click(screen.getByRole('combobox'));
    const input = screen.getByTestId('city-picker-input');

    // Navigate to last item
    fireEvent.keyDown(input, { key: 'ArrowDown' }); // 0 -> Amsterdam
    fireEvent.keyDown(input, { key: 'ArrowDown' }); // 1 -> Berlin
    fireEvent.keyDown(input, { key: 'ArrowDown' }); // 2 -> Rotterdam

    expect(screen.getByTestId('city-picker-option-rotterdam')).toHaveClass(
      'city-picker-option--highlighted'
    );

    // Wrap around
    fireEvent.keyDown(input, { key: 'ArrowDown' }); // wrap -> 0 Amsterdam
    expect(screen.getByTestId('city-picker-option-amsterdam')).toHaveClass(
      'city-picker-option--highlighted'
    );
  });
});
