import { Show, createMemo, createSignal } from 'solid-js';
import { useNavigate, useParams } from '@solidjs/router';

import { Header, Footer } from '@/components/layout';
import { createTodayStatus } from '@/hooks/createTodayStatus';
import { useLightbox } from '@/hooks/useLightbox';
import { usePageTitle } from '@/hooks/usePageTitle';
import { useEventShareMeta } from '@/hooks/useEventShareMeta';
import { shareEventLink } from '@/utils/share';
import { createCitySlug } from '@/utils/eventSlug';

import { useEventPageDetail } from './useEventPageDetail';
import { useEventPageSimilar } from './useEventPageSimilar';
import { useEventDraftViews } from './useEventDraftViews';

import EventPageHero from './hero/EventPageHero';
import EventPageAboutSection from './sections/EventPageAboutSection';
import EventPageProgramSection from './sections/EventPageProgramSection';
import EventPagePeopleSection from './sections/EventPagePeopleSection';
import EventPageSidebar from './EventPageSidebar';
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
  const lightbox = useLightbox();

  usePageTitle(() => detail()?.event.title);
  useEventShareMeta(() => detail());

  const detailValue = () => detail() ?? null;
  const views = useEventDraftViews(detail, params);

  const { similarEvents, similarMatchedByType } = useEventPageSimilar({
    detail,
    venueCity: views.venueCity,
    params,
  });

  const localEntities = createMemo(() => detail()?.entities ?? []);
  const isToday = createTodayStatus(() => views.eventSummary());

  const handleShare = () => {
    const summary = views.eventSummary();
    if (summary) void shareEventLink(summary);
  };

  const handleBack = () => {
    const citySlug = params.citySlug || createCitySlug(views.venueCity());
    navigate(citySlug ? `/cities/${citySlug}` : '/');
  };

  return (
    <div class="event-page">
      <Header />

      <EventPageHero
        detail={detail}
        detailValue={detailValue}
        views={views}
        isToday={isToday}
        posterMedia={views.posterMedia}
        onLightboxOpen={lightbox.openLightbox}
        onOpenCalendar={() => setShowCalendarModal(true)}
        onShare={handleShare}
      />

      <Show when={detail()}>
        <div class="event-page-bound event-page-content-inner">
          <div class="event-page-main">
            <EventPageAboutSection
              aboutExtraParagraphs={views.aboutExtraParagraphs}
              embedUrls={views.embedUrls}
            />

            <EventPageProgramSection
              detail={detailValue}
              venueName={views.venueName}
            />

            <EventPagePeopleSection entities={localEntities} />
          </div>

          <EventPageSidebar
            events={similarEvents()}
            matchedByType={similarMatchedByType()}
            venueCity={views.venueCity()}
            currentEventType={views.currentEventType()}
            onNavigate={navigate}
          />
        </div>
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
        citySlug={params.citySlug || createCitySlug(views.venueCity()) || undefined}
      />
    </div>
  );
}

export default EventPage;
