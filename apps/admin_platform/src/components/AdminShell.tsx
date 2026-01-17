import type { JSX } from 'solid-js';
import { For, Show, createMemo, onMount } from 'solid-js';
import { A } from '@solidjs/router';
import { signOut } from '@/stores/adminAuth';
import { analyticsSyncState, initAnalyticsSync } from '@/stores/analyticsSync';

interface AdminShellProps {
  children?: JSX.Element;
  userEmail: string;
}

const NAV_ITEMS = [
  { href: '/', label: 'Overview', exact: true },
  { href: '/engagement', label: 'Engagement' },
  { href: '/search-quality', label: 'Search Quality' },
  { href: '/content', label: 'Content' },
  { href: '/funnels', label: 'Funnels' },
  { href: '/retention', label: 'Retention & Churn' },
];

export default function AdminShell(props: AdminShellProps) {
  const sync = analyticsSyncState();
  const syncStatus = createMemo(() => sync.status());

  onMount(() => {
    void initAnalyticsSync();
  });

  return (
    <div class="admin-shell">
      <header class="admin-header">
        <h1 class="admin-title">Analytics Command Center</h1>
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

      <div class="admin-layout">
        <aside class="admin-sidebar">
          <div class="admin-user-card">
            <div class="admin-user-label">Signed in</div>
            <div class="admin-user-email">{props.userEmail}</div>
            <button class="admin-button admin-button--ghost" type="button" onClick={() => void signOut()}>
              Sign out
            </button>
          </div>

          <nav class="admin-nav">
            <For each={NAV_ITEMS}>
              {(item) => (
                <A
                  href={item.href}
                  class="admin-nav-link"
                  activeClass="admin-nav-link--active"
                  end={item.exact}
                >
                  {item.label}
                </A>
              )}
            </For>
          </nav>
        </aside>

        <main class="admin-content">{props.children}</main>
      </div>
    </div>
  );
}
