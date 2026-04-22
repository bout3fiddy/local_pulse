import { Show } from 'solid-js';
import type { AuthUser } from '@localpulse/api-contracts';
import CityList from '@/components/CityList';
import { getInitials } from '@/utils/text';
import type { CityContextOption } from '@/utils/cityContext';

interface HeaderMobilePanelProps {
  readonly open: boolean;
  readonly user: AuthUser | null;
  readonly loading: boolean;
  readonly displayName: string;
  readonly userEmail: string;
  readonly avatarUrl: string | null;
  readonly cityOptions: CityContextOption[] | undefined;
  readonly activeCitySlug: string | null;
  readonly onSelectCity: ((slug: string | null) => void) | undefined;
  readonly onEditProfile: () => void;
  readonly onPublish: () => void;
  readonly onSignIn: () => void;
  readonly onSignOut: () => void;
}

function HeaderMobilePanel(props: HeaderMobilePanelProps) {
  return (
    <div class="header-mobile-panel" data-open={props.open}>
      <div class="header-mobile-panel-inner">
        <div class="header-mobile-menu">
          <Show when={props.user}>
            <button
              type="button"
              class="header-mobile-profile"
              onClick={(e) => {
                (e.currentTarget as HTMLElement).blur();
                props.onEditProfile();
              }}
              aria-label="Edit profile"
            >
              <div class="header-mobile-avatar">
                <Show when={props.avatarUrl} fallback={<span>{getInitials(props.displayName)}</span>}>
                  {(url) => <img src={url()} alt="" />}
                </Show>
              </div>
              <div class="header-mobile-profile-info">
                <span class="header-mobile-profile-name">{props.displayName}</span>
                <span class="header-mobile-profile-email">{props.userEmail}</span>
              </div>
            </button>
            <div class="header-mobile-divider" />
          </Show>

          <Show when={props.cityOptions && props.cityOptions.length > 0 && props.onSelectCity}>
            <CityList
              options={props.cityOptions!}
              activeCitySlug={props.activeCitySlug}
              onSelectCity={(slug) => props.onSelectCity!(slug)}
              inline
            />
            <div class="header-mobile-divider" />
          </Show>

          <div class="header-mobile-actions">
            <button
              type="button"
              class="header-mobile-publish skeuo-btn-primary"
              onClick={(e) => {
                (e.currentTarget as HTMLElement).blur();
                props.onPublish();
              }}
            >
              Publish
            </button>
            <Show
              when={!props.user}
              fallback={(
                <button
                  type="button"
                  class="header-mobile-ghost"
                  onClick={props.onSignOut}
                >
                  Sign out
                </button>
              )}
            >
              <button
                type="button"
                class="header-mobile-ghost"
                onClick={(e) => {
                  (e.currentTarget as HTMLElement).blur();
                  props.onSignIn();
                }}
                disabled={props.loading}
              >
                Sign in
              </button>
            </Show>
          </div>
        </div>
      </div>
    </div>
  );
}

export default HeaderMobilePanel;
