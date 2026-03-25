import { useNavigate } from '@solidjs/router';
import { useMobile } from '@/hooks/useMobile';
import { Header, Footer } from '@/components/layout';
import { Button } from '@/components/ui';
import AuthGuard from '@/components/publish/AuthGuard';
import PublishFilterTabs from '@/components/publish/PublishFilterTabs';
import PublishCardGrid from '@/components/publish/PublishCardGrid';
import { usePublishDashboard } from './usePublishDashboard';

function PublishDashboard() {
  const navigate = useNavigate();
  const isMobile = useMobile();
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
      <div style="background-color: var(--color-bg-secondary); min-height: calc(100vh - 64px);">
      <main class="max-w-7xl mx-auto w-full px-12 max-md:px-4">
        <div class="flex items-center justify-start pt-8 pb-2">
          <h1 class="text-[36px] font-extrabold tracking-[-0.02em] text-[#1F1814] font-sans">
            Publish
          </h1>
        </div>

        <div class="flex items-center gap-2 pt-4 flex-wrap [&_.event-filter-tabs]:justify-start [&_.event-filter-tabs]:mb-0 [&_.event-filter-tabs]:flex-wrap">
          <PublishFilterTabs
            activeFilter={dashboard.activeFilter()}
            counts={dashboard.counts()}
            onFilterChange={dashboard.setActiveFilter}
          />
          <Button
            variant="primary"
            size="sm"
            class="ml-auto"
            onClick={() => void navigate('/publish/new')}
          >
            <svg class="size-[13px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M3 16.5v2.25A2.25 2.25 0 0 0 5.25 21h13.5A2.25 2.25 0 0 0 21 18.75V16.5m-13.5-9L12 3m0 0 4.5 4.5M12 3v13.5" />
            </svg>
            {isMobile() ? 'Upload' : 'Upload Posters'}
          </Button>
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
