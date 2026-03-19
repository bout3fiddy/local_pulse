import { DropdownMenu } from '@kobalte/core/dropdown-menu';
import { Show, type JSX } from 'solid-js';
import { getInitials } from '@/utils/text';

interface ProfileMenuProps {
  displayName: string;
  email?: string;
  avatarUrl?: string | null;
  onProfile: () => void;
  onSignOut: () => void;
}

function ProfileMenu(props: ProfileMenuProps): JSX.Element {
  const initials = () => getInitials(props.displayName);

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
          <span class="profile-avatar-fallback">{initials()}</span>
        )}
      </DropdownMenu.Trigger>

      <DropdownMenu.Portal>
        <DropdownMenu.Content class="profile-menu">
          <div class="profile-menu-header">
            <div class="profile-menu-avatar">
              {props.avatarUrl ? (
                <img src={props.avatarUrl} alt="" />
              ) : (
                <span>{initials()}</span>
              )}
            </div>
            <div class="profile-menu-info">
              <span class="profile-menu-name">{props.displayName}</span>
              <Show when={props.email}>
                <span class="profile-menu-email">{props.email}</span>
              </Show>
            </div>
          </div>
          <div class="profile-menu-divider" />
          <div class="profile-menu-items">
            <DropdownMenu.Item class="profile-menu-item" onSelect={props.onProfile}>
              <svg class="profile-menu-item-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <path d="M20 21v-2a4 4 0 00-4-4H8a4 4 0 00-4 4v2" />
                <circle cx="12" cy="7" r="4" />
              </svg>
              Profile
            </DropdownMenu.Item>
            <DropdownMenu.Item class="profile-menu-item" onSelect={props.onSignOut}>
              <svg class="profile-menu-item-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <path d="M9 21H5a2 2 0 01-2-2V5a2 2 0 012-2h4" />
                <polyline points="16 17 21 12 16 7" />
                <line x1="21" y1="12" x2="9" y2="12" />
              </svg>
              Sign out
            </DropdownMenu.Item>
          </div>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu>
  );
}

export default ProfileMenu;
