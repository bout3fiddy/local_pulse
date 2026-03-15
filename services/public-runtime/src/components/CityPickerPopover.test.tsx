import { Show, createContext, createSignal, type JSX, useContext } from 'solid-js';
import { Dynamic } from 'solid-js/web';
import { fireEvent, render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import type { CityContextOption } from '@/utils/cityContext';
import CityPickerPopover from './CityPickerPopover';

vi.mock('@kobalte/core/popover', () => {
  const PopoverContext = createContext<{
    open: () => boolean;
    setOpen: (open: boolean) => void;
  }>();

  const Popover = (props: {
    children: JSX.Element;
    open?: boolean;
    onOpenChange?: (open: boolean) => void;
  }) => {
    const [internalOpen, setInternalOpen] = createSignal(props.open ?? false);
    const open = () => props.open ?? internalOpen();
    const setOpen = (nextOpen: boolean) => {
      props.onOpenChange?.(nextOpen);
      if (props.open === undefined) {
        setInternalOpen(nextOpen);
      }
    };

    return (
      <PopoverContext.Provider value={{ open, setOpen }}>
        <div data-testid="popover">{props.children}</div>
      </PopoverContext.Provider>
    );
  };
  const Trigger = (props: { children: JSX.Element }) => {
    const popover = useContext(PopoverContext);
    return (
      <div data-testid="trigger" onClick={() => popover?.setOpen(!popover.open())}>
        {props.children}
      </div>
    );
  };
  const Portal = (props: { children: JSX.Element }) => <>{props.children}</>;
  const Content = (props: { children: JSX.Element }) => {
    const popover = useContext(PopoverContext);
    return (
      <Show when={popover?.open() ?? true}>
        <div data-testid="content">{props.children}</div>
      </Show>
    );
  };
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
    const popover = useContext(PopoverContext);
    const component = props.as ?? 'button';
    return (
      <Dynamic
        component={component}
        class={props.class}
        role={props.role}
        tabIndex={props.tabIndex}
        aria-label={props['aria-label']}
        aria-selected={props['aria-selected']}
        onClick={() => {
          props.onClick?.();
          popover?.setOpen(false);
        }}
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

    fireEvent.click(screen.getByRole('button', { name: 'Open' }));
    expect(screen.queryByPlaceholderText('Search cities...')).not.toBeInTheDocument();

    const listbox = screen.getByRole('listbox', { name: 'City options' });
    expect(listbox).toHaveAttribute('tabindex', '0');

    fireEvent.focus(listbox);
    fireEvent.keyDown(listbox, { key: 'ArrowDown' });
    fireEvent.keyDown(listbox, { key: 'ArrowDown' });
    fireEvent.keyDown(listbox, { key: 'Enter' });

    expect(onSelectCity).toHaveBeenCalledWith('amsterdam');
    expect(screen.queryByTestId('content')).not.toBeInTheDocument();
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

    fireEvent.click(screen.getByRole('button', { name: 'Open' }));
    const amsterdamOption = screen.getByRole('option', { name: /amsterdam/i });
    expect(amsterdamOption).toHaveAttribute('tabindex', '0');

    fireEvent.focus(amsterdamOption);
    fireEvent.keyDown(amsterdamOption, { key: 'Enter' });

    expect(onSelectCity).toHaveBeenCalledWith('amsterdam');
  });
});
