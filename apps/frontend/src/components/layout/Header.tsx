import { A } from '@solidjs/router';
import { createSignal, Show } from 'solid-js';
import { useAuth, signOut } from '@stores/auth';
import { SearchIcon } from '@/components/icons';
import { SEARCH_PLACEHOLDER } from '@/pages/landing/searchConstants';
import AuthModal from '@/components/AuthModal';
import AuthPopover from '@/components/AuthPopover';
import ProfileMenu from '@/components/ProfileMenu';
import { useMobile } from '@/hooks/useMobile';

interface HeaderProps {
  searchQuery?: string;
  searchActive?: boolean;
  searchOpen?: boolean;
  onSearchOpen?: () => void;
  onSearchClear?: () => void;
}

function Header(props: HeaderProps) {
  const { user, profile, loading, initialized } = useAuth();
  const [showAuthModal, setShowAuthModal] = createSignal(false);
  const isMobile = useMobile();

  const displayName = () => {
    const p = profile();
    if (p?.display_name) return p.display_name;
    if (p?.email) return p.email.split('@')[0];
    const u = user();
    if (u?.email) return u.email.split('@')[0];
    return 'User';
  };

  const avatarUrl = () => profile()?.avatar_url ?? null;
  const hasQuery = () => (props.searchQuery ?? '').length > 0;

  return (
    <>
      <header
        class={`site-header ${props.searchActive ? 'site-header--search-active' : ''} ${props.searchOpen ? 'site-header--search-open' : ''}`}
      >
        <div class="header-inner">
          <div class="header-brand">
            <A href="/" class="header-logo">
              <span class="header-logo-primary">LOCAL</span>
              <span class="header-logo-accent">PULSE</span>
            </A>
          </div>

          <div class="header-search" role="search">
            <label class="sr-only" for="header-search-input">Search events</label>
            <div class="header-search-field">
              <span class="header-search-icon" aria-hidden="true">
                <SearchIcon class="header-search-icon-svg" />
              </span>
              <input
                id="header-search-input"
                type="search"
                class="header-search-input"
                placeholder={SEARCH_PLACEHOLDER}
                value={props.searchQuery ?? ''}
                readOnly
                onFocus={() => props.onSearchOpen?.()}
                onClick={() => props.onSearchOpen?.()}
              />
              <Show when={hasQuery()}>
                <button
                  type="button"
                  class="header-search-clear"
                  onClick={(event) => {
                    event.preventDefault();
                    event.stopPropagation();
                    props.onSearchClear?.();
                  }}
                  aria-label="Clear search"
                >
                  ✕
                </button>
              </Show>
            </div>
          </div>

          <div class="header-actions">
            <Show
              when={initialized()}
              fallback={(
                <div class="header-action-button opacity-50">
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
                  onSignOut={() => void signOut()}
                />
              </Show>
            </Show>
          </div>
        </div>
      </header>
      <Show when={isMobile() && !user()}>
        <AuthModal open={showAuthModal()} onOpenChange={setShowAuthModal} />
      </Show>
    </>
  );
}

export default Header;
