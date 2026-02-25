import type { JSX } from 'solid-js';
import { render, screen, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import ProfileMenu from './ProfileMenu';

vi.mock('@kobalte/core/dropdown-menu', () => {
  const DropdownMenu = (props: { children: JSX.Element }) => (
    <div data-testid="dropdown-menu">{props.children}</div>
  );
  const Trigger = (props: { children: JSX.Element; 'aria-label'?: string }) => (
    <button type="button" aria-label={props['aria-label']}>
      {props.children}
    </button>
  );
  const Portal = (props: { children: JSX.Element }) => <>{props.children}</>;
  const Content = (props: { children: JSX.Element }) => (
    <div data-testid="dropdown-content">{props.children}</div>
  );
  const Item = (props: { children: JSX.Element; onSelect?: () => void }) => (
    <button type="button" onClick={() => props.onSelect?.()}>
      {props.children}
    </button>
  );

  const DropdownComponent = DropdownMenu as typeof DropdownMenu & {
    Trigger: typeof Trigger;
    Portal: typeof Portal;
    Content: typeof Content;
    Item: typeof Item;
  };

  DropdownComponent.Trigger = Trigger;
  DropdownComponent.Portal = Portal;
  DropdownComponent.Content = Content;
  DropdownComponent.Item = Item;

  return { DropdownMenu: DropdownComponent };
});

describe('ProfileMenu', () => {
  it('renders avatar fallback when no avatar url', () => {
    render(() => (
      <ProfileMenu
        displayName="Jane Doe"
        onProfile={vi.fn()}
        onPrivacySettings={vi.fn()}
        onSignOut={vi.fn()}
      />
    ));

    expect(screen.getByText('?')).toBeInTheDocument();
  });

  it('renders avatar image when provided', () => {
    render(() => (
      <ProfileMenu
        displayName="Jane Doe"
        avatarUrl="https://example.com/avatar.jpg"
        onProfile={vi.fn()}
        onPrivacySettings={vi.fn()}
        onSignOut={vi.fn()}
      />
    ));

    const img = document.querySelector('img.profile-avatar-image');
    expect(img).not.toBeNull();
    expect(img).toHaveAttribute('src', 'https://example.com/avatar.jpg');
  });

  it('fires menu item handlers', () => {
    const onProfile = vi.fn();
    const onPrivacySettings = vi.fn();
    const onSignOut = vi.fn();

    render(() => (
      <ProfileMenu
        displayName="Jane Doe"
        onProfile={onProfile}
        onPrivacySettings={onPrivacySettings}
        onSignOut={onSignOut}
      />
    ));

    fireEvent.click(screen.getByText('Profile'));
    fireEvent.click(screen.getByText('Privacy settings'));
    fireEvent.click(screen.getByText('Sign out'));

    expect(onProfile).toHaveBeenCalledTimes(1);
    expect(onPrivacySettings).toHaveBeenCalledTimes(1);
    expect(onSignOut).toHaveBeenCalledTimes(1);
  });
});
