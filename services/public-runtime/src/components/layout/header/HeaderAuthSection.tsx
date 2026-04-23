import { Show } from 'solid-js';
import type { AuthUser } from '@localpulse/api-contracts';
import AuthPopover from '@/components/AuthPopover';
import ProfileMenu from '@/components/ProfileMenu';

interface HeaderAuthSectionProps {
  readonly initialized: boolean;
  readonly user: AuthUser | null;
  readonly loading: boolean;
  readonly isMobile: boolean;
  readonly displayName: string;
  readonly userEmail: string;
  readonly avatarUrl: string | null;
  readonly onRequestMobileSignIn: () => void;
  readonly onEditProfile: () => void;
  readonly onSignOut: () => void;
}

function HeaderAuthSection(props: HeaderAuthSectionProps) {
  return (
    <Show
      when={props.initialized}
      fallback={(
        <div class="header-cta opacity-50">
          <span>...</span>
        </div>
      )}
    >
      <Show
        when={props.user}
        fallback={(
          <Show
            when={props.isMobile}
            fallback={(
              <AuthPopover
                trigger={(
                  <button type="button" class="header-cta" disabled={props.loading}>
                    Sign in
                  </button>
                )}
              />
            )}
          >
            <button
              type="button"
              class="header-cta"
              onClick={props.onRequestMobileSignIn}
              disabled={props.loading}
            >
              Sign in
            </button>
          </Show>
        )}
      >
        <ProfileMenu
          displayName={props.displayName}
          email={props.userEmail}
          avatarUrl={props.avatarUrl}
          onProfile={props.onEditProfile}
          onSignOut={props.onSignOut}
        />
      </Show>
    </Show>
  );
}

export default HeaderAuthSection;
