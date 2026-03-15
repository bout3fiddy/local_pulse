import type { JSX } from 'solid-js';
import { Dynamic } from 'solid-js/web';
import { fireEvent, render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import type { CityContextOption } from '@/utils/cityContext';
import CityPickerPopover from './CityPickerPopover';

vi.mock('@kobalte/core/popover', () => {
  const Popover = (props: { children: JSX.Element }) => (
    <div data-testid="popover">{props.children}</div>
  );
  const Trigger = (props: { children: JSX.Element }) => (
    <div data-testid="trigger">{props.children}</div>
  );
  const Portal = (props: { children: JSX.Element }) => <>{props.children}</>;
  const Content = (props: { children: JSX.Element }) => (
    <div data-testid="content">{props.children}</div>
  );
  const CloseButton = (props: {
    as?: keyof JSX.IntrinsicElements;
    children?: JSX.Element;
    class?: string;
    role?: JSX.HTMLAttributes<HTMLElement>['role'];
    tabIndex?: number;
    'aria-label'?: string;
    'aria-selected'?: boolean;
    onClick?: () => void;
    onFocus?: () => void;
  }) => {
    const component = props.as ?? 'button';
    return (
      <Dynamic
        component={component}
        class={props.class}
        role={props.role}
        tabIndex={props.tabIndex}
        aria-label={props['aria-label']}
        aria-selected={props['aria-selected']}
        onClick={props.onClick}
        onFocus={props.onFocus}
      >
        {props.children}
      </Dynamic>
    );
  };

  const PopoverComponent = Popover as typeof Popover & {
    Trigger: typeof Trigger;
    Portal: typeof Portal;
    Content: typeof Content;
    CloseButton: typeof CloseButton;
  };

  PopoverComponent.Trigger = Trigger;
  PopoverComponent.Portal = Portal;
  PopoverComponent.Content = Content;
  PopoverComponent.CloseButton = CloseButton;

  return { Popover: PopoverComponent };
});

const OPTIONS: CityContextOption[] = [
  { city: 'Amsterdam', slug: 'amsterdam', count: 12 },
  { city: 'Rotterdam', slug: 'rotterdam', count: 8 },
];

describe('CityPickerPopover', () => {
  it('supports Arrow/Enter selection when the search input is hidden', () => {
    const onSelectCity = vi.fn();

    render(() => (
      <CityPickerPopover
        trigger={<button type="button">Open</button>}
        options={OPTIONS}
        activeCitySlug={null}
        onSelectCity={onSelectCity}
      />
    ));

    expect(screen.queryByPlaceholderText('Search cities...')).not.toBeInTheDocument();

    const listbox = screen.getByRole('listbox', { name: 'City options' });
    expect(listbox).toHaveAttribute('tabindex', '0');

    fireEvent.focus(listbox);
    fireEvent.keyDown(listbox, { key: 'ArrowDown' });
    fireEvent.keyDown(listbox, { key: 'ArrowDown' });
    fireEvent.keyDown(listbox, { key: 'Enter' });

    expect(onSelectCity).toHaveBeenCalledWith('amsterdam');
  });

  it('renders focusable options for keyboard-only users', () => {
    const onSelectCity = vi.fn();

    render(() => (
      <CityPickerPopover
        trigger={<button type="button">Open</button>}
        options={OPTIONS}
        activeCitySlug={null}
        onSelectCity={onSelectCity}
      />
    ));

    const amsterdamOption = screen.getByRole('option', { name: /amsterdam/i });
    expect(amsterdamOption).toHaveAttribute('tabindex', '0');

    fireEvent.focus(amsterdamOption);
    fireEvent.keyDown(amsterdamOption, { key: 'Enter' });

    expect(onSelectCity).toHaveBeenCalledWith('amsterdam');
  });
});
