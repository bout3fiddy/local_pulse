import { A } from '@solidjs/router';
import { createSignal, Show } from 'solid-js';
import { useAuth } from '@stores/auth';
import LoginModal from '@components/LoginModal';
import LogoutModal from '@components/LogoutModal';

function Header() {
  const { user, profile, loading, initialized } = useAuth();
  const [showLoginModal, setShowLoginModal] = createSignal(false);
  const [showLogoutModal, setShowLogoutModal] = createSignal(false);

  const displayName = () => {
    const p = profile();
    if (p?.display_name) return p.display_name;
    if (p?.email) return p.email.split('@')[0];
    const u = user();
    if (u?.email) return u.email.split('@')[0];
    return 'User';
  };

  return (
    <>
      <header class="terminal-header">
        <div class="header-statusbar">
          <A href="/" class="status-block block-dark">
            <span class="block-label">LOCAL</span>
            <span class="block-value text-accent-cyan">PULSE</span>
          </A>
          
          <A href="/" class="status-block block-nav">
            <span class="block-value">EVENTS</span>
          </A>
          <A href="/timeline" class="status-block block-nav">
            <span class="block-value">TIMELINE</span>
          </A>
          <A href="/about" class="status-block block-nav">
            <span class="block-value">ABOUT</span>
          </A>
          
          <div class="status-block-spacer" />
          
          <Show
            when={initialized()}
            fallback={
              <div class="status-block block-auth opacity-50">
                <span class="block-icon">...</span>
              </div>
            }
          >
            <Show
              when={user()}
              fallback={
                <button
                  type="button"
                  class="status-block block-auth"
                  onClick={() => setShowLoginModal(true)}
                  disabled={loading()}
                >
                  <span class="block-icon">👤</span>
                  <span class="block-value">LOGIN</span>
                </button>
              }
            >
              <button
                type="button"
                class="status-block block-auth block-auth-active"
                onClick={() => setShowLogoutModal(true)}
                disabled={loading()}
              >
                <span class="block-icon">✓</span>
                <span class="block-value truncate max-w-[100px]">{displayName()}</span>
              </button>
            </Show>
          </Show>
        </div>
      </header>

      <LoginModal open={showLoginModal()} onOpenChange={setShowLoginModal} />
      <LogoutModal open={showLogoutModal()} onOpenChange={setShowLogoutModal} />
    </>
  );
}

export default Header;
