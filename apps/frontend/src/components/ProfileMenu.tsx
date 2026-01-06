import { DropdownMenu } from '@kobalte/core/dropdown-menu';
import type { JSX } from 'solid-js';

interface ProfileMenuProps {
  displayName: string;
  avatarUrl?: string | null;
  onProfile: () => void;
  onPrivacySettings: () => void;
  onSignOut: () => void;
}

function ProfileMenu(props: ProfileMenuProps): JSX.Element {
  return (
    <DropdownMenu gutter={20}>
      <DropdownMenu.Trigger class="profile-trigger" aria-label={`Profile menu for ${props.displayName}`}>
        {props.avatarUrl ? (
          <img
            src={props.avatarUrl}
            alt=""
            class="profile-avatar-image"
            loading="lazy"
            decoding="async"
          />
        ) : (
          <span class="profile-avatar-fallback">?</span>
        )}
      </DropdownMenu.Trigger>

      <DropdownMenu.Portal>
        <DropdownMenu.Content class="profile-menu">
          <DropdownMenu.Item class="profile-menu-item" onSelect={props.onProfile}>
            Profile
          </DropdownMenu.Item>
          <DropdownMenu.Item class="profile-menu-item" onSelect={props.onPrivacySettings}>
            Privacy settings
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
