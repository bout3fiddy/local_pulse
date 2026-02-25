import type { JSX } from 'solid-js';
import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import AuthPopover from './AuthPopover';

vi.mock('@/components/AuthPanel', () => ({
  default: () => <div data-testid="auth-panel">Auth panel</div>,
}));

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

  const PopoverComponent = Popover as typeof Popover & {
    Trigger: typeof Trigger;
    Portal: typeof Portal;
    Content: typeof Content;
  };

  PopoverComponent.Trigger = Trigger;
  PopoverComponent.Portal = Portal;
  PopoverComponent.Content = Content;

  return { Popover: PopoverComponent };
});

describe('AuthPopover', () => {
  it('renders trigger and auth panel', () => {
    render(() => <AuthPopover trigger={<button type="button">Open</button>} />);

    expect(screen.getByText('Open')).toBeInTheDocument();
    expect(screen.getByTestId('auth-panel')).toBeInTheDocument();
  });
});
