import { DropdownMenu } from '@kobalte/core/dropdown-menu';
import type { JSX } from 'solid-js';

interface ProfileMenuProps {
  displayName: string;
  avatarUrl?: string | null;
  onSignOut: () => void;
}

function ProfileMenu(props: ProfileMenuProps): JSX.Element {
  const initial = () => props.displayName.charAt(0).toUpperCase();

  return (
    <DropdownMenu>
      <DropdownMenu.Trigger class="profile-trigger">
        <span class="profile-avatar" aria-hidden="true">
          {props.avatarUrl ? (
            <img src={props.avatarUrl} alt="" class="profile-avatar-image" />
          ) : (
            <span class="profile-avatar-fallback">{initial()}</span>
          )}
        </span>
        <span class="profile-name">{props.displayName}</span>
      </DropdownMenu.Trigger>

      <DropdownMenu.Portal>
        <DropdownMenu.Content class="profile-menu">
          <DropdownMenu.Item class="profile-menu-item">
            <a href="/profile" class="profile-menu-link">Profile</a>
          </DropdownMenu.Item>
          <DropdownMenu.Item class="profile-menu-item" onSelect={props.onSignOut}>
            Sign out
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu>
  );
}

export default ProfileMenu;
