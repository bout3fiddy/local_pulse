import { useNavigate } from '@solidjs/router';
import { Header, Footer } from '@/components/layout';
import { Button } from '@/components/ui';
import AuthGuard from '@/components/publish/AuthGuard';
import PublishFilterTabs from '@/components/publish/PublishFilterTabs';
import PublishCardGrid from '@/components/publish/PublishCardGrid';
import { usePublishDashboard } from './usePublishDashboard';
import { usePageTitle } from '@/hooks/usePageTitle';

function PublishDashboard() {
  usePageTitle(() => 'Publish');
  const navigate = useNavigate();
  const dashboard = usePublishDashboard();

  const handleDelete = (id: string) => {
    const item = dashboard.filteredItems().find((i) => i.id === id);
    if (item?.kind === 'published') {
      void dashboard.handleDeletePublished(id);
    } else {
      void dashboard.handleDeleteDraft(id);
    }
  };

  return (
    <AuthGuard>
      <Header
        backLabel="Back to events"
        onBack={() => void navigate('/')}
      />
      <div class="page-content-shell">
      <main class="max-w-7xl mx-auto w-full px-12 max-md:px-4">
        <div class="flex items-center justify-between pt-8 pb-2">
          <h1 class="text-[36px] font-extrabold tracking-[-0.02em] text-[#1F1814] font-sans">
            Publish
          </h1>
          <Button
            variant="action"
            size="md"
            onClick={() => void navigate('/publish/new')}
          >
            <svg class="size-[13px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <line x1="12" y1="5" x2="12" y2="19" />
              <line x1="5" y1="12" x2="19" y2="12" />
            </svg>
            Create draft
          </Button>
        </div>

        <div class="pt-4 [&_.event-filter-tabs]:justify-start [&_.event-filter-tabs]:mb-0">
          <PublishFilterTabs
            activeFilter={dashboard.activeFilter()}
            counts={dashboard.counts()}
            onFilterChange={dashboard.setActiveFilter}
          />
        </div>

        <div class="pt-6 pb-8">
          <PublishCardGrid
            items={dashboard.filteredItems()}
            loading={dashboard.loading()}
            onDelete={handleDelete}
            onRetry={(id) => void dashboard.handleRetryDraft(id)}
          />
        </div>
      </main>
      <Footer />
      </div>
    </AuthGuard>
  );
}

export default PublishDashboard;
