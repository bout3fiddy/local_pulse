import { A } from '@solidjs/router';
import { createEffect, createSignal, Show } from 'solid-js';
import { useAuth } from '@stores/auth';
import LoginModal from '@components/LoginModal';
import LogoutModal from '@components/LogoutModal';
import { SearchIcon } from '@/components/icons';

interface HeaderProps {
  searchQuery?: string;
  showSearch?: boolean;
  isSearchMode?: boolean;
  onSearchFocus?: () => void;
  onSearchInput?: (value: string) => void;
  onSearchClear?: () => void;
}

function Header(props: HeaderProps) {
  const { user, profile, loading, initialized } = useAuth();
  const [showLoginModal, setShowLoginModal] = createSignal(false);
  const [showLogoutModal, setShowLogoutModal] = createSignal(false);
  const [mobileNavOpen, setMobileNavOpen] = createSignal(false);
  const searchEnabled = () => props.showSearch ?? false;
  const searchMode = () => props.isSearchMode ?? false;

  const displayName = () => {
    const p = profile();
    if (p?.display_name) return p.display_name;
    if (p?.email) return p.email.split('@')[0];
    const u = user();
    if (u?.email) return u.email.split('@')[0];
    return 'User';
  };

  createEffect(() => {
    if (searchMode()) {
      setMobileNavOpen(false);
    }
  });

  const toggleMobileNav = () => {
    setMobileNavOpen((open) => !open);
  };

  const closeMobileNav = () => {
    setMobileNavOpen(false);
  };

  return (
    <>
      <header class={`site-header ${searchMode() ? 'site-header--search' : ''}`}>
        <div class="header-inner">
          <Show when={!searchMode()}>
            <div class="header-left">
              <A href="/" class="header-logo" onClick={closeMobileNav}>
                <span class="header-logo-primary">LOCAL</span>
                <span class="header-logo-accent">PULSE</span>
              </A>

              <nav class="header-nav" aria-label="Primary navigation">
                <A href="/" class="header-nav-link" activeClass="is-active" onClick={closeMobileNav}>
                  Events
                </A>
                <A href="/timeline" class="header-nav-link" activeClass="is-active" onClick={closeMobileNav}>
                  Timeline
                </A>
                <A href="/about" class="header-nav-link" activeClass="is-active" onClick={closeMobileNav}>
                  About
                </A>
              </nav>
            </div>
          </Show>

          <div class={`header-actions ${searchMode() ? 'header-actions--search' : ''}`}>
            <Show when={searchEnabled()}>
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
                    placeholder="Search events"
                    value={props.searchQuery ?? ''}
                    onInput={(e) => props.onSearchInput?.(e.currentTarget.value)}
                    onFocus={() => props.onSearchFocus?.()}
                  />
                  <Show when={(props.searchQuery ?? '').length > 0}>
                    <button
                      type="button"
                      class="header-search-clear"
                      onClick={(e) => {
                        e.preventDefault();
                        e.stopPropagation();
                        props.onSearchClear?.();
                      }}
                      aria-label="Clear search"
                    >
                      ✕
                    </button>
                  </Show>
                </div>
              </div>
            </Show>

            <Show when={!searchMode()}>
              <>
                <button
                  type="button"
                  class="header-action-button header-menu-toggle"
                  onClick={toggleMobileNav}
                  aria-label="Toggle navigation menu"
                  aria-expanded={mobileNavOpen()}
                  aria-controls="mobile-nav-panel"
                >
                  Menu
                </button>

                <Show
                  when={initialized()}
                  fallback={
                    <div class="header-action-button opacity-50">
                      <span>...</span>
                    </div>
                  }
                >
                  <Show
                    when={user()}
                    fallback={(
                      <button
                        type="button"
                        class="header-action-button"
                        onClick={() => setShowLoginModal(true)}
                        disabled={loading()}
                      >
                        <span>👤</span>
                        <span>Login</span>
                      </button>
                    )}
                  >
                    <button
                      type="button"
                      class="header-action-button header-auth-button--active"
                      onClick={() => setShowLogoutModal(true)}
                      disabled={loading()}
                    >
                      <span>✓</span>
                      <span class="truncate max-w-[120px]">{displayName()}</span>
                    </button>
                  </Show>
                </Show>
              </>
            </Show>
          </div>
        </div>

        <Show when={!searchMode()}>
          <nav
            id="mobile-nav-panel"
            class={`mobile-nav-panel ${mobileNavOpen() ? 'is-open' : ''}`}
            aria-hidden={!mobileNavOpen()}
            aria-label="Primary navigation"
          >
            <A href="/" class="mobile-nav-link" activeClass="is-active" onClick={closeMobileNav}>Events</A>
            <A href="/timeline" class="mobile-nav-link" activeClass="is-active" onClick={closeMobileNav}>Timeline</A>
            <A href="/about" class="mobile-nav-link" activeClass="is-active" onClick={closeMobileNav}>About</A>
          </nav>
        </Show>
      </header>

      <LoginModal open={showLoginModal()} onOpenChange={setShowLoginModal} />
      <LogoutModal open={showLogoutModal()} onOpenChange={setShowLogoutModal} />
    </>
  );
}

export default Header;
