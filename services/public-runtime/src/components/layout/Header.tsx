import { A, useNavigate } from '@solidjs/router';
import { batch, createSignal, Show, createMemo } from 'solid-js';
import { useAuth, signOut } from '@/stores/auth';
import AuthModal from '@/components/AuthModal';
import AuthPopover from '@/components/AuthPopover';
import CityList from '@/components/CityList';
import CityPickerPopover from '@/components/CityPickerPopover';
import OnboardingModal from '@/components/OnboardingModal';
import ProfileMenu from '@/components/ProfileMenu';
import { useMobile } from '@/design-system/hooks/useMobile';
import { useReadyDrafts, type ReadyDraftsResult } from '@/hooks/useReadyDrafts';
import { setAuthIntent, clearAuthIntent } from '@/utils/authIntent';
import { getInitials } from '@/utils/text';
import type { CityContextOption } from '@/utils/cityContext';

interface HeaderProps {
  onPublish?: () => void;
  onLogoClick?: () => void;
  draftsPollingEnabled?: () => boolean;
  readyDrafts?: ReadyDraftsResult;
  cityOptions?: CityContextOption[];
  activeCitySlug?: string | null;
  onCityChange?: (slug: string | null) => void;
  /** Show a back button next to the logo (e.g. "Back to events"). */
  backLabel?: string;
  onBack?: () => void;
}

const PUBLISH_URL = '/publish';

function Header(props: HeaderProps) {
  const navigate = useNavigate();
  const { user, profile, loading, initialized, isAuthenticated } = useAuth();
  const [showAuthModal, setShowAuthModal] = createSignal(false);
  const [showPublishAuthModal, setShowPublishAuthModal] = createSignal(false);
  const [showOnboardingModal, setShowOnboardingModal] = createSignal(false);
  const [showMobileMenu, setShowMobileMenu] = createSignal(false);
  const isMobile = useMobile();
  const activeCityLabel = createMemo(() => {
    const slug = props.activeCitySlug;
    if (!slug) return 'All cities';
    const match = props.cityOptions?.find((o) => o.slug === slug);
    return match?.city ?? 'All cities';
  });
  const hasCityOptions = createMemo(() => (props.cityOptions?.length ?? 0) > 0);
  const readyDrafts = props.readyDrafts ?? useReadyDrafts(isAuthenticated, props.draftsPollingEnabled);

  // Determine button text based on ready drafts
  const publishButtonText = createMemo(() => {
    if (!readyDrafts.hasReadyDrafts()) return 'Publish';
    const count = readyDrafts.readyCount();
    return count > 1 ? 'Review Drafts' : 'Review Draft';
  });

  const showProcessingBadge = createMemo(
    () => !readyDrafts.hasReadyDrafts() && readyDrafts.processingCount() > 0
  );

  const handlePublishAuthPopoverChange = (open: boolean) => {
    if (open) {
      setAuthIntent('upload');
    } else if (!user()) {
      clearAuthIntent();
    }
  };

  const handlePublishAuthModalChange = (open: boolean) => {
    batch(() => {
      setShowPublishAuthModal(open);
      if (!open && !user()) {
        clearAuthIntent();
      }
    });
  };

  const handlePublishClick = () => {
    if (user()) {
      if (props.onPublish) {
        props.onPublish();
        return;
      }
      void navigate(PUBLISH_URL);
      return;
    }
    if (isMobile()) {
      batch(() => {
        setAuthIntent('upload');
        setShowPublishAuthModal(true);
      });
    }
  };

  const displayName = () => {
    const p = profile();
    if (p?.display_name) return p.display_name;
    if (p?.email) return p.email.split('@')[0];
    const u = user();
    if (u?.email) return u.email.split('@')[0];
    return 'User';
  };

  const userEmail = () => {
    const p = profile();
    if (p?.email) return p.email;
    return user()?.email ?? '';
  };

  const avatarUrl = () => profile()?.avatar_url ?? null;

  return (
    <>
      <header class="site-header" data-mobile-open={showMobileMenu() ? '' : undefined}>
        <div class="header-inner">
          <div class="header-brand">
            <A
              href="/"
              class="header-logo"
              onClick={() => {
                props.onLogoClick?.();
              }}
            >
              <span class="header-logo-primary">local</span>
              <span class="header-logo-accent">Pulse</span>
            </A>
            <Show when={props.backLabel}>
              <button
                type="button"
                class="event-page-back-btn"
                onClick={() => props.onBack?.()}
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 18 9 12 15 6" /></svg>
                {props.backLabel}
              </button>
            </Show>
          </div>

          <div class="header-actions">
          <Show when={hasCityOptions() && props.onCityChange}>
            <Show
              when={!isMobile()}
              fallback={(
                <button
                  type="button"
                  class="header-city-btn"
                  classList={{ 'header-city-btn--muted': !props.activeCitySlug }}
                  onClick={() => setShowMobileMenu(true)}
                >
                  <svg class="header-city-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                    <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0118 0z" />
                    <circle cx="12" cy="10" r="3" />
                  </svg>
                  <span>{activeCityLabel()}</span>
                </button>
              )}
            >
              <CityPickerPopover
                trigger={(
                  <button
                    type="button"
                    class="header-city-btn"
                    classList={{ 'header-city-btn--muted': !props.activeCitySlug }}
                  >
                    <svg class="header-city-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                      <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0118 0z" />
                      <circle cx="12" cy="10" r="3" />
                    </svg>
                    <span>{activeCityLabel()}</span>
                  </button>
                )}
                options={props.cityOptions!}
                activeCitySlug={props.activeCitySlug ?? null}
                onSelectCity={props.onCityChange!}
              />
            </Show>
          </Show>

          <Show when={isMobile()}>
            <button
              type="button"
              class="header-burger"
              onClick={() => setShowMobileMenu(!showMobileMenu())}
              aria-label="Menu"
              aria-expanded={showMobileMenu()}
            >
              <span class="header-burger-icon">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" class="header-burger-icon-hamburger">
                  <path d="M4 6h16M4 12h16M4 18h16" />
                </svg>
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" class="header-burger-icon-close">
                  <path d="M18 6L6 18M6 6l12 12" />
                </svg>
              </span>
            </button>
          </Show>

          <Show
            when={user() || isMobile()}
              fallback={(
                <AuthPopover
                  trigger={(
                    <button
                      type="button"
                      class="header-publish-btn"
                      classList={{
                        'header-publish-btn--review': readyDrafts.hasReadyDrafts(),
                        'header-publish-btn--processing': showProcessingBadge(),
                      }}
                      aria-busy={showProcessingBadge()}
                    >
                      <Show when={showProcessingBadge()} fallback={publishButtonText()}>
                        <span class="header-publish-processing-text">Processing</span>
                        <span class="header-publish-spinner" aria-hidden="true" />
                      </Show>
                    </button>
                  )}
                  onOpenChange={handlePublishAuthPopoverChange}
                />
              )}
            >
              <button
                type="button"
                class="header-publish-btn"
                classList={{
                  'header-publish-btn--review': readyDrafts.hasReadyDrafts(),
                  'header-publish-btn--processing': showProcessingBadge(),
                }}
                onClick={handlePublishClick}
                aria-busy={showProcessingBadge()}
              >
                <Show when={showProcessingBadge()} fallback={publishButtonText()}>
                  <span class="header-publish-processing-text">Processing</span>
                  <span class="header-publish-spinner" aria-hidden="true" />
                </Show>
              </button>
            </Show>

            <Show
              when={initialized()}
              fallback={(
                <div class="header-cta opacity-50">
                  <span>...</span>
                </div>
              )}
            >
              <Show
                when={user()}
                fallback={(
                  <Show
                    when={isMobile()}
                    fallback={(
                      <AuthPopover
                        trigger={(
                          <button type="button" class="header-cta" disabled={loading()}>
                            Sign in
                          </button>
                        )}
                      />
                    )}
                  >
                    <button
                      type="button"
                      class="header-cta"
                      onClick={() => setShowAuthModal(true)}
                      disabled={loading()}
                    >
                      Sign in
                    </button>
                  </Show>
                )}
              >
                <ProfileMenu
                  displayName={displayName()}
                  email={userEmail()}
                  avatarUrl={avatarUrl()}
                  onProfile={() => setShowOnboardingModal(true)}
                  onSignOut={() => void signOut()}
                />
              </Show>
            </Show>
          </div>
        </div>

        <Show when={isMobile()}>
          <div class="header-mobile-panel" data-open={showMobileMenu()}>
            <div class="header-mobile-panel-inner">
              <div class="header-mobile-menu">
                {/* Profile section (signed-in only) */}
                <Show when={user()}>
                  <button
                    type="button"
                    class="header-mobile-profile"
                    onClick={(e) => {
                      (e.currentTarget as HTMLElement).blur();
                      setShowMobileMenu(false);
                      setShowOnboardingModal(true);
                    }}
                    aria-label="Edit profile"
                  >
                    <div class="header-mobile-avatar">
                      <Show when={avatarUrl()} fallback={<span>{getInitials(displayName())}</span>}>
                        {(url) => <img src={url()} alt="" />}
                      </Show>
                    </div>
                    <div class="header-mobile-profile-info">
                      <span class="header-mobile-profile-name">{displayName()}</span>
                      <span class="header-mobile-profile-email">{userEmail()}</span>
                    </div>
                  </button>
                  <div class="header-mobile-divider" />
                </Show>

                {/* Inline city selector */}
                <Show when={hasCityOptions() && props.onCityChange}>
                  <CityList
                    options={props.cityOptions!}
                    activeCitySlug={props.activeCitySlug ?? null}
                    onSelectCity={(slug) => {
                      props.onCityChange!(slug);
                      setShowMobileMenu(false);
                    }}
                    inline
                  />
                  <div class="header-mobile-divider" />
                </Show>

                {/* Action buttons (side by side) */}
                <div class="header-mobile-actions">
                  <button
                    type="button"
                    class="header-mobile-publish skeuo-btn-primary"
                    onClick={(e) => {
                      (e.currentTarget as HTMLElement).blur();
                      setShowMobileMenu(false);
                      handlePublishClick();
                    }}
                  >
                    Publish
                  </button>
                  <Show
                    when={!user()}
                    fallback={
                      <button
                        type="button"
                        class="header-mobile-ghost"
                        onClick={() => {
                          setShowMobileMenu(false);
                          void signOut();
                        }}
                      >
                        Sign out
                      </button>
                    }
                  >
                    <button
                      type="button"
                      class="header-mobile-ghost"
                      onClick={(e) => {
                        (e.currentTarget as HTMLElement).blur();
                        setShowMobileMenu(false);
                        setShowAuthModal(true);
                      }}
                      disabled={loading()}
                    >
                      Sign in
                    </button>
                  </Show>
                </div>
              </div>
            </div>
          </div>
        </Show>
      </header>
      <Show when={isMobile() && !user()}>
        <AuthModal open={showAuthModal()} onOpenChange={setShowAuthModal} />
        <AuthModal
          open={showPublishAuthModal()}
          onOpenChange={handlePublishAuthModalChange}
          titleSuffix="to publish your event"
        />
      </Show>
      <Show when={user()}>
        <OnboardingModal open={showOnboardingModal()} onOpenChange={setShowOnboardingModal} />
      </Show>
    </>
  );
}

export default Header;
