import { useNavigate } from '@solidjs/router';
import { batch, createSignal, Show, createMemo } from 'solid-js';
import { useAuth, signOut } from '@/stores/auth';
import AuthModal from '@/components/AuthModal';
import OnboardingModal from '@/components/OnboardingModal';
import { useMobile } from '@/design-system/hooks/useMobile';
import { useReadyDrafts, type ReadyDraftsResult } from '@/hooks/useReadyDrafts';
import { setAuthIntent, clearAuthIntent } from '@/utils/authIntent';
import type { CityContextOption } from '@/utils/cityContext';
import HeaderAuthSection from './header/HeaderAuthSection';
import HeaderBrand from './header/HeaderBrand';
import HeaderCityControl from './header/HeaderCityControl';
import HeaderMobilePanel from './header/HeaderMobilePanel';
import HeaderPublishCta from './header/HeaderPublishCta';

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
    return props.cityOptions?.find((o) => o.slug === slug)?.city ?? 'All cities';
  });
  const hasCityOptions = createMemo(() => (props.cityOptions?.length ?? 0) > 0);
  const readyDrafts = props.readyDrafts ?? useReadyDrafts(isAuthenticated, props.draftsPollingEnabled);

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
      if (!open && !user()) clearAuthIntent();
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
    return user()?.email?.split('@')[0] ?? 'User';
  };

  const userEmail = () => profile()?.email ?? user()?.email ?? '';
  const avatarUrl = () => profile()?.avatar_url ?? null;

  return (
    <>
      <header class="site-header" data-mobile-open={showMobileMenu() ? '' : undefined}>
        <div class="header-inner">
          <HeaderBrand
            onLogoClick={props.onLogoClick}
            backLabel={props.backLabel}
            onBack={props.onBack}
          />

          <div class="header-actions">
            <Show when={hasCityOptions() && props.onCityChange}>
              <HeaderCityControl
                options={props.cityOptions!}
                activeCitySlug={props.activeCitySlug ?? null}
                activeCityLabel={activeCityLabel()}
                isMobile={isMobile()}
                onSelectCity={props.onCityChange!}
                onMobileOpenMenu={() => setShowMobileMenu(true)}
              />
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

            <HeaderPublishCta
              readyDrafts={readyDrafts}
              useDirectClick={Boolean(user()) || isMobile()}
              onClick={handlePublishClick}
              onAuthPopoverChange={handlePublishAuthPopoverChange}
            />

            <HeaderAuthSection
              initialized={initialized()}
              user={user()}
              loading={loading()}
              isMobile={isMobile()}
              displayName={displayName()}
              userEmail={userEmail()}
              avatarUrl={avatarUrl()}
              onRequestMobileSignIn={() => setShowAuthModal(true)}
              onEditProfile={() => setShowOnboardingModal(true)}
              onSignOut={() => void signOut()}
            />
          </div>
        </div>

        <Show when={isMobile()}>
          <HeaderMobilePanel
            open={showMobileMenu()}
            user={user()}
            loading={loading()}
            displayName={displayName()}
            userEmail={userEmail()}
            avatarUrl={avatarUrl()}
            cityOptions={props.cityOptions}
            activeCitySlug={props.activeCitySlug ?? null}
            onSelectCity={
              props.onCityChange
                ? (slug) => {
                    props.onCityChange!(slug);
                    setShowMobileMenu(false);
                  }
                : undefined
            }
            onEditProfile={() => {
              setShowMobileMenu(false);
              setShowOnboardingModal(true);
            }}
            onPublish={() => {
              setShowMobileMenu(false);
              handlePublishClick();
            }}
            onSignIn={() => {
              setShowMobileMenu(false);
              setShowAuthModal(true);
            }}
            onSignOut={() => {
              setShowMobileMenu(false);
              void signOut();
            }}
          />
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
