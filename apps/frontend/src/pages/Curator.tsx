import { Show, Suspense, createMemo, createResource, lazy } from 'solid-js';
import { useParams } from '@solidjs/router';
import { Header, Footer, PageContainer } from '@/components/layout';
import EventGallery from '@/components/EventGallery';
import { fetchCuratorProfile } from '@/lib/api/creators';
import { ApiError } from '@/lib/api';
import { Skeleton } from '@/components/ui';
import { useEventExpansion } from './landing/useEventExpansion';

const loadEventExpansion = () => import('@/components/EventExpansion');
const EventExpansion = lazy(loadEventExpansion);

const GRID_SKELETON_COUNT = 12;
const PROFILE_EVENTS_LIMIT = 60;

function Curator() {
  const params = useParams();

  const [profile, { refetch }] = createResource(
    () => params.curatorId,
    async (curatorId) => {
      if (!curatorId) return null;
      return await fetchCuratorProfile(curatorId, { limit: PROFILE_EVENTS_LIMIT });
    }
  );

  const curator = createMemo(() => profile()?.curator ?? null);
  const events = createMemo(() => profile()?.events ?? []);
  const eventCount = createMemo(() => profile()?.count ?? events().length);
  const isLoading = createMemo(() => profile.loading);

  const errorMessage = createMemo(() => {
    const err = profile.error;
    if (!err) return null;
    if (err instanceof ApiError && err.status === 404) {
      return 'Curator not found';
    }
    return 'Unable to load curator profile';
  });

  const curatorName = createMemo(() => curator()?.display_name?.trim() || 'Curator');
  const curatorInitials = createMemo(() => {
    const name = curator()?.display_name?.trim();
    if (!name) return '?';
    const parts = name.split(' ').filter(Boolean);
    return parts.slice(0, 2).map((part) => part[0]).join('').toUpperCase();
  });

  const { expandedEvent, handleEventClick, handleCloseExpansion } = useEventExpansion(events);

  return (
    <>
      <Header />
      <main class="creator-page">
        <PageContainer>
          <Show
            when={!errorMessage()}
            fallback={(
              <div class="creator-profile-hero">
                <div class="creator-profile-header">
                  <div class="curator-avatar curator-avatar--lg">
                    <span class="curator-avatar-fallback">?</span>
                  </div>
                  <div class="creator-profile-meta">
                    <span class="creator-profile-label">Curator</span>
                    <h1 class="creator-profile-title">Curator profile unavailable</h1>
                    <p class="creator-profile-subtitle">{errorMessage()}</p>
                  </div>
                </div>
              </div>
            )}
          >
            <div class="creator-profile-hero">
              <div class="creator-profile-header">
                <div class="curator-avatar curator-avatar--lg">
                  <Show
                    when={!isLoading() && curator()?.avatar_url}
                    fallback={<span class="curator-avatar-fallback">{curatorInitials()}</span>}
                  >
                    <img
                      src={curator()!.avatar_url!}
                      alt={curatorName()}
                      class="curator-avatar-image"
                      loading="lazy"
                    />
                  </Show>
                </div>
                <div class="creator-profile-meta">
                  <span class="creator-profile-label">Curator</span>
                  <Show
                    when={!isLoading()}
                    fallback={<Skeleton width="w-48" height="h-8" />}
                  >
                    <h1 class="creator-profile-title">{curatorName()}</h1>
                  </Show>
                  <Show
                    when={!isLoading()}
                    fallback={<Skeleton width="w-64" height="h-4" />}
                  >
                    <p class="creator-profile-subtitle">Curating events on Local Pulse.</p>
                  </Show>
                  <Show
                    when={!isLoading()}
                    fallback={<Skeleton width="w-32" height="h-4" />}
                  >
                    <div class="creator-profile-stats">
                      <span>{eventCount()} events</span>
                    </div>
                  </Show>
                </div>
              </div>
            </div>
          </Show>

          <div class="creator-profile-section">
            <div class="creator-profile-section-header">
              <h2 class="creator-profile-section-title">Curated posters</h2>
              <Show when={!isLoading() && !errorMessage()}>
                <span class="creator-profile-section-count">{eventCount()} results</span>
              </Show>
            </div>
            <EventGallery
              events={events()}
              loading={isLoading()}
              skeletonCount={GRID_SKELETON_COUNT}
              onEventClick={handleEventClick}
              errorMessage={errorMessage()}
              onRetry={() => refetch()}
              showEmptyState={!isLoading() && !errorMessage()}
              emptyMessage="No curated events yet."
            />
          </div>
        </PageContainer>
      </main>
      <Footer />

      <Show when={expandedEvent()}>
        <Suspense
          fallback={(
            <div class="modal-backdrop">
              <div class="flex items-center justify-center w-full h-full">
                <Skeleton width="w-10" height="h-10" rounded="full" />
              </div>
            </div>
          )}
        >
          <EventExpansion
            event={expandedEvent()!}
            onClose={handleCloseExpansion}
          />
        </Suspense>
      </Show>
    </>
  );
}

export default Curator;
