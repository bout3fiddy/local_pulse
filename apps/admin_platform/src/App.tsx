import { onMount, Show, type JSX } from 'solid-js';
import { Route, Router } from '@solidjs/router';
import AdminShell from '@/components/AdminShell';
import LoadingBlock from '@/components/LoadingBlock';
import { authState, initAdminAuth } from '@/stores/adminAuth';
import ContentPage from '@/pages/Content';
import CostsPage from '@/pages/Costs';
import EngagementPage from '@/pages/Engagement';
import FunnelsPage from '@/pages/Funnels';
import LoginPage from '@/pages/Login';
import NotFoundPage from '@/pages/NotFound';
import OverviewPage from '@/pages/Overview';
import ReliabilityPage from '@/pages/Reliability';
import RetentionPage from '@/pages/Retention';
import SearchQualityPage from '@/pages/SearchQuality';
import AcquisitionPage from '@/pages/Acquisition';

function AdminLayout(props: { children?: JSX.Element }) {
  const state = authState();

  onMount(() => {
    void initAdminAuth();
  });

  return (
    <Show
      when={!state.loading()}
      fallback={
        <div class="login-shell">
          <LoadingBlock label="Loading admin session..." />
        </div>
      }
    >
      <Show when={state.user()} fallback={<LoginPage error={state.error()} />}>
        {(user) => <AdminShell userEmail={user().email ?? 'admin'}>{props.children}</AdminShell>}
      </Show>
    </Show>
  );
}

export default function App() {
  return (
    <Router root={AdminLayout}>
      <Route path="/" component={OverviewPage} />
      <Route path="/engagement" component={EngagementPage} />
      <Route path="/search-quality" component={SearchQualityPage} />
      <Route path="/content" component={ContentPage} />
      <Route path="/funnels" component={FunnelsPage} />
      <Route path="/retention" component={RetentionPage} />
      <Route path="/reliability" component={ReliabilityPage} />
      <Route path="/costs" component={CostsPage} />
      <Route path="/acquisition" component={AcquisitionPage} />
      <Route path="*404" component={NotFoundPage} />
    </Router>
  );
}
