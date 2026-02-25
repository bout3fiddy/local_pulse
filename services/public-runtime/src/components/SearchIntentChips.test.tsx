/// <reference types="node" />
import { readFileSync } from 'node:fs';
import { fireEvent, render, screen } from '@solidjs/testing-library';
import { createSignal } from 'solid-js';
import { describe, expect, it, vi } from 'vitest';
import SearchIntentChips from './SearchIntentChips';

describe('SearchIntentChips', () => {
  it('renders time and city chips through shared track primitive', () => {
    render(() => (
      <SearchIntentChips
        timeIntent={null}
        onTimeIntentChange={() => undefined}
        city={null}
        cityOptions={['Amsterdam', 'Utrecht']}
        onCityChange={() => undefined}
      />
    ));

    expect(screen.getByRole('button', { name: /today/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /weekend/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /amsterdam/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /utrecht/i })).toBeInTheDocument();
    expect(
      screen.getByLabelText(/quick filters/i).querySelector('.event-filter-indicator')
    ).toBeInTheDocument();
  });

  it('toggles time intent and city filters', () => {
    const onTimeIntentChange = vi.fn();
    const onCityChange = vi.fn();
    render(() => (
      <SearchIntentChips
        timeIntent="today"
        onTimeIntentChange={onTimeIntentChange}
        city={null}
        cityOptions={['Amsterdam']}
        onCityChange={onCityChange}
      />
    ));

    fireEvent.click(screen.getByRole('button', { name: /today/i }));
    fireEvent.click(screen.getByRole('button', { name: /weekend/i }));
    fireEvent.click(screen.getByRole('button', { name: /amsterdam/i }));

    expect(onTimeIntentChange).toHaveBeenNthCalledWith(1, null);
    expect(onTimeIntentChange).toHaveBeenNthCalledWith(2, 'weekend');
    expect(onCityChange).toHaveBeenNthCalledWith(1, 'Amsterdam');
  });

  it('marks active chips with shared active class', () => {
    render(() => (
      <SearchIntentChips
        timeIntent="weekend"
        onTimeIntentChange={() => undefined}
        city="Amsterdam"
        cityOptions={['Amsterdam']}
        onCityChange={() => undefined}
      />
    ));

    expect(screen.getByRole('button', { name: /weekend/i })).toHaveClass(
      'event-filter-tab--active'
    );
    expect(screen.getByRole('button', { name: /weekend/i })).toHaveClass(
      'search-intent-chip--active'
    );
    expect(screen.getByRole('button', { name: /amsterdam/i })).toHaveClass(
      'event-filter-tab--active'
    );
  });

  it('can render city-only chips when time intents are hidden', () => {
    render(() => (
      <SearchIntentChips
        timeIntent={null}
        onTimeIntentChange={() => undefined}
        city={null}
        cityOptions={['Amsterdam']}
        onCityChange={() => undefined}
        showTimeIntents={false}
      />
    ));

    expect(screen.queryByRole('button', { name: /today/i })).toBeNull();
    expect(screen.queryByRole('button', { name: /weekend/i })).toBeNull();
    expect(screen.getByRole('button', { name: /amsterdam/i })).toBeInTheDocument();
  });

  it('reactively renders chips when options load after first render', async () => {
    const [cityOptions, setCityOptions] = createSignal<string[]>([]);
    render(() => (
      <SearchIntentChips
        timeIntent={null}
        onTimeIntentChange={() => undefined}
        city={null}
        cityOptions={cityOptions()}
        onCityChange={() => undefined}
        showTimeIntents={false}
      />
    ));

    expect(screen.queryByLabelText(/quick filters/i)).toBeNull();

    setCityOptions(['Amsterdam']);

    expect(await screen.findByRole('button', { name: /amsterdam/i })).toBeInTheDocument();
  });

  it('keeps quick-filter indicator anchored to a contained horizontal track', () => {
    const css = readFileSync(
      `${process.cwd()}/../../libs/web/design-system/styles/components/_search-intent-chips.css`,
      'utf8'
    );

    expect(css).toMatch(/\.search-intent-chips\s*{[\s\S]*position:\s*relative;/);
    expect(css).toMatch(/\.search-intent-chips\s*{[\s\S]*flex-wrap:\s*nowrap;/);
    expect(css).toMatch(/\.search-intent-chips\s*{[\s\S]*overflow-x:\s*auto;/);
  });
});
