import type { JSX } from 'solid-js';
import { For, Show, createMemo, createSignal, onMount } from 'solid-js';
import { A } from '@solidjs/router';
import { signOut } from '@/stores/adminAuth';
import { analyticsSyncState, initAnalyticsSync } from '@/stores/analyticsSync';

interface AdminShellProps {
  children?: JSX.Element;
  userEmail: string;
}

const NAV_TABS = [
  { href: '/', label: 'Overview', exact: true },
  { href: '/engagement', label: 'Engagement' },
  { href: '/search-quality', label: 'Search Quality' },
  { href: '/content', label: 'Content' },
  { href: '/funnels', label: 'Funnels' },
  { href: '/retention', label: 'Retention & Churn' },
  { href: '/reliability', label: 'Reliability' },
  { href: '/costs', label: 'Costs' },
  { href: '/acquisition', label: 'Acquisition' },
];

export default function AdminShell(props: AdminShellProps) {
  const [menuOpen, setMenuOpen] = createSignal(false);
  const sync = analyticsSyncState();
  const syncStatus = createMemo(() => sync.status());

  onMount(() => {
    void initAnalyticsSync();
  });

  const toggleMenu = () => setMenuOpen(!menuOpen());
  const closeMenu = () => setMenuOpen(false);

  return (
    <div class="admin-shell">
      <header class="admin-header">
        <div class="admin-header-row">
          <h1 class="admin-title">Analytics Command Center</h1>
          {/* Mobile menu button */}
          <button
            type="button"
            class="admin-menu-btn"
            onClick={toggleMenu}
            aria-label="Toggle menu"
            aria-expanded={menuOpen()}
          >
            <svg
              class="admin-menu-icon"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <Show when={!menuOpen()} fallback={<path d="M18 6 6 18M6 6l12 12" />}>
                <path d="M4 6h16M4 12h16M4 18h16" />
              </Show>
            </svg>
          </button>
        </div>
        <Show when={sync.syncing()}>
          <div class="admin-sync-banner">
            Sync in progress — showing last synced data until refresh completes.
          </div>
        </Show>
        <Show when={!sync.syncing() && syncStatus()?.status === 'failed'}>
          <div class="admin-sync-banner admin-sync-banner--error">
            Sync failed. {syncStatus()?.error_message ?? 'Check logs for details.'}
          </div>
        </Show>
      </header>

      {/* Mobile dropdown menu */}
      <Show when={menuOpen()}>
        <div class="admin-mobile-menu">
          <div class="admin-mobile-menu-section">
            <div class="admin-mobile-menu-label">Signed in as</div>
            <div class="admin-mobile-menu-email">{props.userEmail}</div>
          </div>
          <div class="admin-mobile-menu-divider" />
          <div class="admin-mobile-menu-section">
            <div class="admin-category-header">
              <svg
                class="admin-category-icon"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <path d="M3 3v18h18" />
                <path d="m19 9-5 5-4-4-3 3" />
              </svg>
              <span>User KPIs</span>
            </div>
          </div>
          <div class="admin-mobile-menu-divider" />
          <button
            class="admin-mobile-menu-btn"
            type="button"
            onClick={() => {
              closeMenu();
              void signOut();
            }}
          >
            Sign out
          </button>
        </div>
      </Show>

      <div class="admin-layout">
        {/* Desktop sidebar - hidden on mobile */}
        <aside class="admin-sidebar">
          <div class="admin-user-card">
            <div class="admin-user-label">Signed in</div>
            <div class="admin-user-email">{props.userEmail}</div>
            <button class="admin-button admin-button--ghost" type="button" onClick={() => void signOut()}>
              Sign out
            </button>
          </div>

          <div class="admin-category-pane">
            <div class="admin-category-header">
              <svg
                class="admin-category-icon"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <path d="M3 3v18h18" />
                <path d="m19 9-5 5-4-4-3 3" />
              </svg>
              <span>User KPIs</span>
            </div>
          </div>
        </aside>

        <main class="admin-content">
          <nav class="admin-content-tabs">
            <For each={NAV_TABS}>
              {(item) => (
                <A
                  href={item.href}
                  class="admin-tab"
                  activeClass="admin-tab--active"
                  end={item.exact}
                >
                  {item.label}
                </A>
              )}
            </For>
          </nav>
          {props.children}
        </main>
      </div>
    </div>
  );
}
