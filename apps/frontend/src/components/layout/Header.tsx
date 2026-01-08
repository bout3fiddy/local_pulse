import { A } from '@solidjs/router';
import { createSignal, Show, createMemo } from 'solid-js';
import { useAuth, signOut } from '@stores/auth';
import AuthModal from '@/components/AuthModal';
import AuthPopover from '@/components/AuthPopover';
import OnboardingModal from '@/components/OnboardingModal';
import ProfileMenu from '@/components/ProfileMenu';
import { useMobile } from '@/hooks/useMobile';
import { useReadyDrafts } from '@/hooks/useReadyDrafts';
import { setAuthIntent, clearAuthIntent } from '@/utils/authIntent';

interface HeaderProps {
  searchActive?: boolean;
  onPublish?: () => void;
  onPrivacySettings?: () => void;
  draftsPollingEnabled?: () => boolean;
  onSearch?: () => void;
}

function Header(props: HeaderProps) {
  const { user, profile, loading, initialized, isAuthenticated } = useAuth();
  const [showAuthModal, setShowAuthModal] = createSignal(false);
  const [showPublishAuthModal, setShowPublishAuthModal] = createSignal(false);
  const [showOnboardingModal, setShowOnboardingModal] = createSignal(false);
  const isMobile = useMobile();
  const { hasReadyDrafts, readyCount, processingCount } = useReadyDrafts(
    isAuthenticated,
    props.draftsPollingEnabled
  );

  // Determine button text based on ready drafts
  const publishButtonText = createMemo(() => {
    if (!hasReadyDrafts()) return 'Publish';
    const count = readyCount();
    return count > 1 ? 'Review Drafts' : 'Review Draft';
  });

  // Use strong CTA styling when there are ready drafts
  const publishButtonClass = createMemo(() => {
    const base = 'header-publish-btn';
    return hasReadyDrafts() ? `${base} header-publish-btn--review` : base;
  });

  const showProcessingBadge = createMemo(
    () => !hasReadyDrafts() && processingCount() > 0
  );

  const handlePublishAuthPopoverChange = (open: boolean) => {
    if (open) {
      setAuthIntent('upload');
    } else if (!user()) {
      clearAuthIntent();
    }
  };

  const handlePublishAuthModalChange = (open: boolean) => {
    setShowPublishAuthModal(open);
    if (!open && !user()) {
      clearAuthIntent();
    }
  };

  const handlePublishClick = () => {
    if (user()) {
      props.onPublish?.();
    } else if (isMobile()) {
      setAuthIntent('upload');
      setShowPublishAuthModal(true);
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

  const avatarUrl = () => profile()?.avatar_url ?? null;

  return (
    <>
      <header
        class={`site-header ${props.searchActive ? 'site-header--search-active' : ''}`}
      >
        <div class="header-inner">
          <div class="header-brand">
            <A href="/" class="header-logo">
              <span class="header-logo-primary">local</span>
              <span class="header-logo-accent">Pulse</span>
            </A>
          </div>

        <div class="header-actions">
          <Show when={props.onSearch}>
            <button
              type="button"
              class="header-cta"
              onClick={() => props.onSearch?.()}
            >
              Search
            </button>
          </Show>
          <Show
            when={user() || isMobile()}
              fallback={(
                <AuthPopover
                  trigger={(
                    <button type="button" class={publishButtonClass()}>
                      {publishButtonText()}
                      <Show when={showProcessingBadge()}>
                        <span class="header-publish-badge">
                          Processing
                        </span>
                      </Show>
                    </button>
                  )}
                  onOpenChange={handlePublishAuthPopoverChange}
                />
              )}
            >
              <button
                type="button"
                class={publishButtonClass()}
                onClick={handlePublishClick}
              >
                {publishButtonText()}
                <Show when={showProcessingBadge()}>
                  <span class="header-publish-badge">
                    Processing
                  </span>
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
                  avatarUrl={avatarUrl()}
                  onProfile={() => setShowOnboardingModal(true)}
                  onPrivacySettings={() => props.onPrivacySettings?.()}
                  onSignOut={() => void signOut()}
                />
              </Show>
            </Show>
          </div>
        </div>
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
