import { Show, Suspense, createMemo, createResource, lazy, type Accessor } from 'solid-js';
import type { EventSummary } from '@/types/event';
import { Header, Footer, PageContainer } from '@/components/layout';
import EventGallery from '@/components/EventGallery';
import { ApiError } from '@/lib/api';
import { Skeleton } from '@/components/ui';
import { useEventExpansion } from './landing/useEventExpansion';
import { getInitials } from '@/utils/text';

const loadEventExpansion = () => import('@/components/EventExpansion');
const EventExpansion = lazy(loadEventExpansion);

const GRID_SKELETON_COUNT = 12;
const PROFILE_EVENTS_LIMIT = 60;

export interface CreatorProfileData<TCreator> {
  creator: TCreator | null;
  events: EventSummary[];
  count: number;
}

interface CreatorProfilePageProps<TCreator> {
  param: Accessor<string | undefined>;
  fetchProfile: (id: string, limit: number) => Promise<CreatorProfileData<TCreator> | null>;
  label: string;
  name: (creator: TCreator | null) => string | null;
  avatarUrl?: (creator: TCreator | null) => string | null;
  subtitle: string;
  sectionTitle: string;
  emptyMessage: string;
  notFoundMessage: string;
  genericErrorMessage: string;
  countLabel: string;
}

function CreatorProfilePage<TCreator>(props: CreatorProfilePageProps<TCreator>) {
  const [profile, { refetch }] = createResource(
    () => props.param(),
    async (id) => {
      if (!id) return null;
      return await props.fetchProfile(id, PROFILE_EVENTS_LIMIT);
    }
  );

  const creator = createMemo(() => profile()?.creator ?? null);
  const events = createMemo(() => profile()?.events ?? []);
  const eventCount = createMemo(() => profile()?.count ?? events().length);
  const isLoading = createMemo(() => profile.loading);

  const errorMessage = createMemo(() => {
    const err = profile.error;
    if (!err) return null;
    if (err instanceof ApiError && err.status === 404) {
      return props.notFoundMessage;
    }
    return props.genericErrorMessage;
  });

  const creatorName = createMemo(() => props.name(creator())?.trim() || props.label);
  const creatorInitials = createMemo(() => getInitials(props.name(creator())));
  const creatorAvatarUrl = createMemo(() =>
    props.avatarUrl ? props.avatarUrl(creator()) : null
  );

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
                  <div class="creator-avatar creator-avatar--lg">
                    <span class="creator-avatar-fallback">?</span>
                  </div>
                  <div class="creator-profile-meta">
                    <span class="creator-profile-label">{props.label}</span>
                    <h1 class="creator-profile-title">{props.label} profile unavailable</h1>
                    <p class="creator-profile-subtitle">{errorMessage()}</p>
                  </div>
                </div>
              </div>
            )}
          >
            <div class="creator-profile-hero">
              <div class="creator-profile-header">
                <div class="creator-avatar creator-avatar--lg">
                  <Show
                    when={!isLoading() && creatorAvatarUrl()}
                    fallback={<span class="creator-avatar-fallback">{creatorInitials()}</span>}
                  >
                    <img
                      src={creatorAvatarUrl()!}
                      alt={creatorName()}
                      class="creator-avatar-image"
                      loading="lazy"
                    />
                  </Show>
                </div>
                <div class="creator-profile-meta">
                  <span class="creator-profile-label">{props.label}</span>
                  <Show
                    when={!isLoading()}
                    fallback={<Skeleton width="w-48" height="h-8" />}
                  >
                    <h1 class="creator-profile-title">{creatorName()}</h1>
                  </Show>
                  <Show
                    when={!isLoading()}
                    fallback={<Skeleton width="w-64" height="h-4" />}
                  >
                    <p class="creator-profile-subtitle">{props.subtitle}</p>
                  </Show>
                  <Show
                    when={!isLoading()}
                    fallback={<Skeleton width="w-32" height="h-4" />}
                  >
                    <div class="creator-profile-stats">
                      <span>{eventCount()} {props.countLabel}</span>
                    </div>
                  </Show>
                </div>
              </div>
            </div>
          </Show>

          <div class="creator-profile-section">
            <div class="creator-profile-section-header">
              <h2 class="creator-profile-section-title">{props.sectionTitle}</h2>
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
              emptyMessage={props.emptyMessage}
            />
          </div>
        </PageContainer>
      </main>
      <Footer />

      <Show when={expandedEvent()}>
        <Suspense
          fallback={(
            <>
              <div class="modal-overlay" />
              <div class="modal-container">
                <div class="flex items-center justify-center w-full h-full">
                  <Skeleton width="w-10" height="h-10" rounded="full" />
                </div>
              </div>
            </>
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

export default CreatorProfilePage;
