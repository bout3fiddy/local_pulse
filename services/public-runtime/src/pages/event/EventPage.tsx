import { Show, createMemo, createSignal } from 'solid-js';
import { useNavigate, useParams } from '@solidjs/router';

import { Header, Footer } from '@/components/layout';
import { clearEventListCache } from '@/lib/cache/eventListCache';
import { createTodayStatus } from '@/hooks/createTodayStatus';
import { useLightbox } from '@/hooks/useLightbox';
import { usePageTitle } from '@/hooks/usePageTitle';
import { shareEventLink } from '@/utils/share';

import { useEventPageDetail } from './useEventPageDetail';
import { useEventPageEditSession } from './useEditSession';
import { useEventPageEmbedDraft } from './useEventPageEmbedDraft';
import { useEventPageSimilar } from './useEventPageSimilar';
import { useEventDraftViews } from './useEventDraftViews';
import { useEventMediaEdit } from './useEventMediaEdit';
import { useEntityMutations } from './useEntityMutations';
import { isEventPreviewMode } from './eventPageUtils';

import EventPageHero from './hero/EventPageHero';
import EventPageAboutSection from './sections/EventPageAboutSection';
import EventPageProgramSection from './sections/EventPageProgramSection';
import EventPagePeopleSection from './sections/EventPagePeopleSection';
import EventPageEntitySheetOverlays from './sections/EventPageEntitySheetOverlays';
import EventPageSidebar from './EventPageSidebar';
import EventPageEmpty from './EventPageEmpty';
import EventPageModals from './EventPageModals';

function EventPage() {
  const params = useParams<{
    eventSlug: string;
    citySlug?: string;
    posterId?: string;
  }>();
  const navigate = useNavigate();

  const { detail, refetchDetail, canEdit, setSkipCache, fetchError } =
    useEventPageDetail(params);

  const [showCalendarModal, setShowCalendarModal] = createSignal(false);
  const [entitySheetIndex, setEntitySheetIndex] = createSignal<number | null>(null);
  const [creatingEntity, setCreatingEntity] = createSignal(false);
  const lightbox = useLightbox();

  usePageTitle(() => detail()?.event.title);

  // Coordinated reset: each hook pushes its own cleanup so the edit session's
  // onCancel / onSaveSuccess can fan out without forward-referencing any hook.
  const resetHandlers: Array<() => void> = [];
  const resetEditState = () => {
    for (const fn of resetHandlers) fn();
  };

  const editSession = useEventPageEditSession(
    detail,
    () => detail()?.poster.poster_id,
    {
      onSaveSuccess: async () => {
        resetEditState();
        setSkipCache(true);
        clearEventListCache();
        await refetchDetail();
      },
      navigate,
      onCancel: resetEditState,
    },
  );

  const detailValue = () => detail() ?? null;
  const views = useEventDraftViews(detail, editSession, params);

  const media = useEventMediaEdit({
    detail,
    editSession,
    posterMedia: views.posterMedia,
  });
  resetHandlers.push(() => media.crop.reset());

  const embedDraft = useEventPageEmbedDraft({
    detail,
    embedUrls: views.embedUrls,
    onChange: (next) => editSession.updateDraft('embed_urls', next),
    isEditing: editSession.isEditing,
  });
  resetHandlers.push(() => embedDraft.resetDraft());

  const displayEmbedUrls = createMemo(() => {
    const draft = embedDraft.draftEmbedUrls();
    if (draft !== null) return draft.map((e) => e.url);
    return views.embedUrls();
  });

  const { similarEvents, similarMatchedByType } = useEventPageSimilar({
    detail,
    venueCity: views.venueCity,
    params,
  });

  const mutations = useEntityMutations({ detail, refetchDetail });
  const localEntities = createMemo(() => detail()?.entities ?? []);

  const isToday = createTodayStatus(() => views.eventSummary());

  const ticketingDraftValue = () =>
    editSession.draft().ticketing_url ??
    detail()?.poster.ticketing_url ??
    '';

  const handleShare = () => {
    const summary = views.eventSummary();
    if (summary) void shareEventLink(summary);
  };

  const handleBack = () => {
    navigate(isEventPreviewMode(params) ? '/publish' : '/');
  };

  const handleCancel = () => {
    resetEditState();
    editSession.exitEditMode();
  };

  return (
    <div class="event-page">
      <Header
        backLabel={
          isEventPreviewMode(params) ? 'Back to drafts' : 'Back to events'
        }
        onBack={handleBack}
      />

      <EventPageHero
        detail={detail}
        detailValue={detailValue}
        editSession={editSession}
        canEdit={canEdit}
        views={views}
        isToday={isToday}
        ticketingDraftValue={ticketingDraftValue}
        editPrimaryMedia={media.editPrimaryMedia}
        inlineMediaItems={media.inlineMediaItems}
        posterMedia={views.posterMedia}
        onLightboxOpen={lightbox.openLightbox}
        onAddFiles={media.crop.handleFilesWithCrop}
        onSetPrimary={(id) => {
          media.inlineMedia.setPrimary(id);
          editSession.markDirty();
        }}
        onRemoveItem={(id) => {
          media.inlineMedia.remove(id);
          editSession.markDirty();
        }}
        onReplaceItem={(id, file) => {
          media.inlineMedia.replaceItem(id, file);
          editSession.markDirty();
        }}
        onOpenCalendar={() => setShowCalendarModal(true)}
        onShare={handleShare}
        onEnterEdit={() => editSession.enterEditMode()}
        onSave={() => void editSession.save()}
        onCancel={handleCancel}
      />

      <Show when={detail()}>
        <div class="event-page-bound event-page-content-inner">
          <div class="event-page-main">
            <EventPageAboutSection
              editSession={editSession}
              aboutExtraParagraphs={views.aboutExtraParagraphs}
              embedUrls={views.embedUrls}
              displayEmbedUrls={displayEmbedUrls}
              onEmbedDelete={embedDraft.handleEmbedDelete}
              onEmbedChange={embedDraft.handleEmbedChange}
            />

            <EventPageProgramSection
              detail={detailValue}
              editSession={editSession}
              venueName={views.venueName}
            />

            <EventPagePeopleSection
              entities={localEntities}
              editSession={editSession}
              onOpenEntity={setEntitySheetIndex}
              onStartCreate={() => setCreatingEntity(true)}
              onRemoveEntity={(entity) => {
                const eid = entity.entity_id;
                if (eid !== undefined && eid !== null) void mutations.remove(eid);
              }}
            />

            <EventPageEntitySheetOverlays
              entities={localEntities}
              creatingEntity={creatingEntity}
              entitySheetIndex={entitySheetIndex}
              editSession={editSession}
              mutations={mutations}
              onCloseCreate={() => setCreatingEntity(false)}
              onCloseSheet={() => setEntitySheetIndex(null)}
            />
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
        crop={media.crop}
        lightbox={lightbox}
        previewMode={() => isEventPreviewMode(params)}
        previewPosterId={() => params.posterId ?? null}
        onPreviewBack={handleBack}
        onPublishComplete={() => navigate('/publish')}
      />

      <Footer />
    </div>
  );
}

export default EventPage;
