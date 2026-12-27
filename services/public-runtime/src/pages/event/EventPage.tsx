import { For, Show, createEffect, createMemo, createSignal, on, onCleanup } from 'solid-js';
import { A, useNavigate, useParams } from '@solidjs/router';

import { Header, Footer } from '@/components/layout';
import Spinner from '@/design-system/primitives/Spinner';
import { useLightbox } from '@/hooks/useLightbox';
import { usePageTitle } from '@/hooks/usePageTitle';
import { useEventShareMeta } from '@/hooks/useEventShareMeta';
import { count } from '@/lib/counter';
import { shareEventLink } from '@/utils/share';

import { useEventPageDetail } from './useEventPageDetail';
import { useEventPageSimilar } from './useEventPageSimilar';
import { useEventDraftViews } from './useEventDraftViews';
import { formatEventSchedule } from './eventDateFormat';
import { renderInlineMarkdown } from './richText';

import EventPageFacts from './EventPageFacts';
import EventPagePoster from './EventPagePoster';
import EventPageProgramSection from './sections/EventPageProgramSection';
import EventPageLineupSection from './sections/EventPageLineupSection';
import EventPageEmbedsSection from './sections/EventPageEmbedsSection';
import EventPageSimilar from './EventPageSimilar';
import EventPageEmpty from './EventPageEmpty';
import EventPageModals from './EventPageModals';

function EventPage() {
  const params = useParams<{
    eventSlug: string;
    citySlug?: string;
  }>();
  const navigate = useNavigate();

  const { detail, refetchDetail, fetchError } = useEventPageDetail(params);

  const [showCalendarModal, setShowCalendarModal] = createSignal(false);
  const [copied, setCopied] = createSignal(false);
  let copyTimer: ReturnType<typeof setTimeout> | undefined;
  onCleanup(() => {
    if (copyTimer !== undefined) clearTimeout(copyTimer);
  });

  const lightbox = useLightbox();

  usePageTitle(() => detail()?.event.title);
  useEventShareMeta(() => detail());

  const detailValue = () => detail() ?? null;
  const views = useEventDraftViews(detail, params);

  createEffect(
    on(
      () => detail()?.poster?.poster_id,
      (posterId) => {
        if (posterId) count('event_view', views.citySlug());
      },
    ),
  );

  const schedule = createMemo(() => formatEventSchedule(views.effectiveRanges()));

  const { similarEvents, similarMatchedByType } = useEventPageSimilar({
    detail,
    venueCity: views.venueCity,
    params,
  });

  const localEntities = createMemo(() => detail()?.entities ?? []);

  const handleShare = async () => {
    const summary = views.eventSummary();
    if (!summary) return;
    const result = await shareEventLink(summary);
    if (result === 'copied') {
      setCopied(true);
      if (copyTimer !== undefined) clearTimeout(copyTimer);
      copyTimer = setTimeout(() => setCopied(false), 2500);
    }
  };

  const handleBack = () => {
    const slug = views.citySlug();
    navigate(slug ? `/cities/${slug}` : '/');
  };

  return (
    <div class="event-page">
      <Header />

      <Show when={detail() || detail.loading}>
        <main class="event-page-main">
          <nav class="city-breadcrumb" aria-label="Event navigation">
            <A href="/" class="city-breadcrumb-link catalog-desktop-only">
              All countries
            </A>
            <Show when={views.venueCity() && views.citySlug()}>
              <A href={`/cities/${views.citySlug()!}`} class="city-breadcrumb-link">
                {views.venueCity()}
              </A>
            </Show>
            <Show when={views.citySlug() && schedule().primaryDayKey && schedule().breadcrumbDateLabel}>
              <A
                href={`/cities/${views.citySlug()!}?date=${schedule().primaryDayKey!}`}
                class="city-breadcrumb-link"
              >
                {schedule().breadcrumbDateLabel}
              </A>
            </Show>
          </nav>

          <Show
            when={detail()}
            fallback={
              <div class="event-page-loading">
                <Spinner size="md" />
              </div>
            }
          >
            <div class="event-page-grid">
              <h1 class="event-page-title">{views.title()}</h1>

              <EventPagePoster
                title={views.title}
                posterUrl={views.posterUrl}
                posterMedia={views.posterMedia}
                onLightboxOpen={lightbox.openLightbox}
              />

              <EventPageFacts
                schedule={schedule}
                startTimeUnknown={() => detail()?.event.start_time_unknown === true}
                statusText={views.statusText}
                venueName={views.venueName}
                venueCity={views.venueCity}
                venueMapsUrl={views.venueMapsUrl}
                price={views.price}
                kindLabel={views.kindLabel}
                tags={views.tags}
                ticketingUrl={views.ticketingUrl}
                ticketingHost={views.ticketingHost}
                isTicketUnavailable={views.isTicketUnavailable}
                copied={copied}
                onTicketClick={() => count('ticket_click', views.citySlug())}
                onOpenCalendar={() => setShowCalendarModal(true)}
                onShare={() => void handleShare()}
              />

              <div class="event-page-body">
                <Show when={views.aboutParagraphs().length > 0}>
                  <div class="event-page-prose event-page-description">
                    <For each={views.aboutParagraphs()}>
                      {(para) => <p innerHTML={renderInlineMarkdown(para)} />}
                    </For>
                  </div>
                </Show>

                <EventPageProgramSection lineupText={views.lineupText} />

                <EventPageLineupSection
                  entities={localEntities}
                  performers={views.performers}
                />

                <EventPageEmbedsSection embedUrls={views.embedUrls} />
              </div>
            </div>

            <EventPageSimilar
              events={similarEvents()}
              matchedByType={similarMatchedByType()}
              venueCity={views.venueCity()}
              citySlug={views.citySlug()}
            />
          </Show>
        </main>
      </Show>

      <Show when={!detail() && !detail.loading}>
        <EventPageEmpty
          errorMessage={fetchError()}
          onRetry={() => refetchDetail()}
          onBack={handleBack}
        />
      </Show>

      <EventPageModals
        eventSummary={views.eventSummary}
        detail={detailValue}
        title={views.title}
        showCalendar={showCalendarModal}
        setShowCalendar={setShowCalendarModal}
        lightbox={lightbox}
      />

      <Footer
        cityName={views.venueCity() ?? undefined}
        citySlug={views.citySlug() ?? undefined}
      />
    </div>
  );
}

export default EventPage;
