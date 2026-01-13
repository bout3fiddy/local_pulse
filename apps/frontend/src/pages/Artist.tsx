import { Show, Suspense, createMemo, createResource, lazy } from 'solid-js';
import { useParams } from '@solidjs/router';
import { Header, Footer, PageContainer } from '@/components/layout';
import EventGallery from '@/components/EventGallery';
import { fetchArtistProfile } from '@/lib/api/creators';
import { ApiError } from '@/lib/api';
import { Skeleton } from '@/components/ui';
import { useEventExpansion } from './landing/useEventExpansion';

const loadEventExpansion = () => import('@/components/EventExpansion');
const EventExpansion = lazy(loadEventExpansion);

const GRID_SKELETON_COUNT = 12;
const PROFILE_EVENTS_LIMIT = 60;

function Artist() {
  const params = useParams();

  const [profile, { refetch }] = createResource(
    () => params.artistSlug,
    async (artistSlug) => {
      if (!artistSlug) return null;
      return await fetchArtistProfile(artistSlug, { limit: PROFILE_EVENTS_LIMIT });
    }
  );

  const artist = createMemo(() => profile()?.artist ?? null);
  const events = createMemo(() => profile()?.events ?? []);
  const eventCount = createMemo(() => profile()?.count ?? events().length);
  const isLoading = createMemo(() => profile.loading);

  const errorMessage = createMemo(() => {
    const err = profile.error;
    if (!err) return null;
    if (err instanceof ApiError && err.status === 404) {
      return 'Artist not found';
    }
    return 'Unable to load artist profile';
  });

  const artistName = createMemo(() => artist()?.name?.trim() || 'Artist');
  const artistInitials = createMemo(() => {
    const name = artist()?.name?.trim();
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
                    <span class="creator-profile-label">Artist</span>
                    <h1 class="creator-profile-title">Artist profile unavailable</h1>
                    <p class="creator-profile-subtitle">{errorMessage()}</p>
                  </div>
                </div>
              </div>
            )}
          >
            <div class="creator-profile-hero">
              <div class="creator-profile-header">
                <div class="curator-avatar curator-avatar--lg">
                  <span class="curator-avatar-fallback">{artistInitials()}</span>
                </div>
                <div class="creator-profile-meta">
                  <span class="creator-profile-label">Artist</span>
                  <Show
                    when={!isLoading()}
                    fallback={<Skeleton width="w-48" height="h-8" />}
                  >
                    <h1 class="creator-profile-title">{artistName()}</h1>
                  </Show>
                  <Show
                    when={!isLoading()}
                    fallback={<Skeleton width="w-64" height="h-4" />}
                  >
                    <p class="creator-profile-subtitle">Artwork credits across Local Pulse.</p>
                  </Show>
                  <Show
                    when={!isLoading()}
                    fallback={<Skeleton width="w-32" height="h-4" />}
                  >
                    <div class="creator-profile-stats">
                      <span>{eventCount()} posters</span>
                    </div>
                  </Show>
                </div>
              </div>
            </div>
          </Show>

          <div class="creator-profile-section">
            <div class="creator-profile-section-header">
              <h2 class="creator-profile-section-title">Credited posters</h2>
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
              emptyMessage="No credited posters yet."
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

export default Artist;
