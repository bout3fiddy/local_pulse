import {
  Show,
  For,
  createEffect,
  createSignal,
} from 'solid-js';
import { useNavigate } from '@solidjs/router';
import { Header, Footer } from '@/components/layout';
import AuthGuard from '@/components/publish/AuthGuard';
import DateBadge from '@/components/ui/DateBadge';
import EditableEmbed from '@/components/ui/EditableEmbed';
import MediaLightbox from '@/components/ui/MediaLightbox';
import { resolveToEmbedUrl } from '@/lib/embeds';
import DropZone from '@/components/publish/DropZone';
import MediaThumbnailGallery from '@/components/publish/MediaThumbnailGallery';
import CropDialog from '@/components/publish/CropDialog';
import EditActionBar from '@/components/publish/EditActionBar';
import DraftAutosaveBadge from '@/components/publish/DraftAutosaveBadge';
import DraftEntityOverlays from '@/components/publish/DraftEntityOverlays';
import { AutocompleteInput } from '@/components/ui';
import { useCropOnAdd } from '@/hooks/useCropOnAdd';
import { useLightbox } from '@/hooks/useLightbox';
import { usePageTitle } from '@/hooks/usePageTitle';
import { fetchVenueAutocompleteSuggestions } from '@/utils/venueAutocomplete';
import { extractCityFromVenueSuggestion } from '@/utils/venueSuggestion';
import { toCropCoverStyle } from '@/utils/cropTransform';
import DateTimeRangesEditor from '@/components/editors/DateTimeRangesEditor';
import StatusFlagsEditor from '@/components/editors/StatusFlagsEditor';
import TagEditor from '@/components/editors/TagEditor';
import PricingEditor from '@/components/editors/PricingEditor';
import { useCreateDraftState } from './useCreateDraftState';
import EntityRow from '@/components/publish/EntityRow';
import { LocationIcon } from '@/components/publish/entityIcons';
import ContentEditableField from '@/components/editors/ContentEditableField';

// ---- Main component ----

function DraftEventPage() {
  const navigate = useNavigate();
  const flow = useCreateDraftState();
  usePageTitle(() => flow.flowState().draftId ? 'Edit draft' : 'New draft');

  const [entitySheetIndex, setEntitySheetIndex] = createSignal<number | null>(null);
  const [creatingEntity, setCreatingEntity] = createSignal(false);
  const crop = useCropOnAdd(flow.handleFilesAdded);
  const lightbox = useLightbox();

  // ---- DateTime helpers ----

  /** Flat list of all range starts — drives the live badge preview (pip for N>1). */
  const rangeStarts = () => {
    const ranges = flow.eventData.event_datetime_ranges;
    return ranges.map((r) => r.start).filter((s): s is string => !!s);
  };
  const primaryStart = () => rangeStarts()[0] ?? null;

  // Primary media for poster area
  const primaryMedia = () => {
    const media = flow.mediaState().media;
    return media.find((m) => m.isPrimary) ?? media[0] ?? null;
  };
  const primaryPreview = () => primaryMedia()?.previewUrl ?? null;

  const rejectionMessage = () => {
    const r = flow.flowState().rejection;
    if (!r) return null;
    const headline = `Publish was rejected (${r.reason}).`;
    return r.explanation ? `${headline}\n${r.explanation}` : headline;
  };

  // Rendered twice — inline slot for desktop, sticky slot for mobile —
  // so `position: sticky` on mobile has `.event-page` as its containing block.
  const actionBar = (variant: 'inline' | 'mobile') => (
    <div class={`event-page-actions event-page-actions--${variant}`}>
      <EditActionBar
        primaryLabel="Publish"
        pendingLabel="Publishing…"
        pending={flow.flowState().publishing}
        disabled={!flow.canPublish()}
        onPrimary={() => void flow.handlePublish()}
        onCancel={flow.handleCancel}
        errorMessage={rejectionMessage()}
        errorClass="rounded-lg whitespace-pre-line"
      />
    </div>
  );

  // Poster container uses `overflow: hidden`; `toCropCoverStyle` scales the
  // image so the user-chosen crop region exactly fills that container.
  const cropStyle = () => toCropCoverStyle(primaryMedia()?.cropData);

  return (
    <AuthGuard>
      <div class="event-page">
        <Header
          backLabel="Back to drafts"
          onBack={() => void navigate('/publish')}
        />

        {/* Hero */}
        <div class="event-page-hero">
          <div class="event-page-bound event-page-hero-inner">
            {/* Poster column */}
            <div style={{ display: 'flex', 'flex-direction': 'column', gap: '16px', 'flex-shrink': '0' }}>
              <div
                class="event-page-poster"
                style={{ position: 'relative', cursor: primaryPreview() ? 'pointer' : undefined }}
                onClick={() => {
                  const src = primaryPreview();
                  if (src) lightbox.openLightbox(src);
                }}
              >
                <Show
                  when={flow.mediaState().media.length > 0}
                  fallback={
                    <DropZone
                      onAddFiles={crop.handleFilesWithCrop}
                      hasMedia={false}
                    />
                  }
                >
                  <Show when={primaryPreview()}>
                    <Show
                      when={primaryMedia()?.mediaType === 'video'}
                      fallback={
                        <img
                          src={primaryPreview()!}
                          alt="Event poster"
                          style={cropStyle()}
                        />
                      }
                    >
                      <video
                        src={primaryPreview()!}
                        style={{ width: '100%', height: '100%', 'object-fit': 'cover' }}
                        muted
                        autoplay
                        loop
                        playsinline
                      />
                    </Show>
                  </Show>
                </Show>
              </div>
              <Show when={flow.mediaState().media.length > 0}>
                <MediaThumbnailGallery
                  media={flow.mediaState().media}
                  onSetPrimary={flow.handleSetPrimary}
                  onRemove={flow.handleRemoveMedia}
                  onAddFiles={crop.handleFilesWithCrop}
                  onReplace={flow.handleReplaceMedia}
                />
              </Show>
            </div>

            {/* Info column */}
            <div class="event-page-info">
              {/* Date */}
              <div class="event-page-datetime-group">
                <div class="event-page-date-badge">
                  <DateBadge
                    datetime={primaryStart()}
                    datetimes={rangeStarts().length > 0 ? rangeStarts() : null}
                    showTba={true}
                  />
                </div>
                <DateTimeRangesEditor
                  ranges={() => flow.eventData.event_datetime_ranges}
                  onChange={(ranges) => flow.updateEventData({ event_datetime_ranges: ranges })}
                />
              </div>

              {/* Status flags */}
              <div class="event-page-status-flags">
                <StatusFlagsEditor
                  cancelled={() => flow.eventData.is_cancelled}
                  soldOut={() => flow.eventData.is_sold_out}
                  postponed={() => flow.eventData.is_postponed}
                  onToggle={(flag) => {
                    if (flag === 'cancelled') flow.updateEventData({ is_cancelled: !flow.eventData.is_cancelled });
                    else if (flag === 'soldOut') flow.updateEventData({ is_sold_out: !flow.eventData.is_sold_out });
                    else flow.updateEventData({ is_postponed: !flow.eventData.is_postponed });
                  }}
                />
              </div>

              {/* Title */}
              <ContentEditableField
                class="event-page-title event-page-editable"
                placeholder="Event title"
                enterBlurs
                ref={(el) => {
                  createEffect(() => {
                    const val = flow.eventData.title || '';
                    if (document.activeElement !== el) el.textContent = val;
                  });
                }}
                onCommit={(text) =>
                  flow.updateEventData({ title: text })
                }
              />

              {/* Venue — inline autocomplete */}
              <div class="event-page-venue-row">
                <LocationIcon class="event-page-venue-icon" />
                <AutocompleteInput
                  value={flow.eventData.venue_name}
                  onValueChange={(value) => flow.updateEventData({ venue_name: value })}
                  onSelectSuggestion={(s) => {
                    const suggestionTitle = (s.title ?? s.value).trim();
                    const cityCandidate = extractCityFromVenueSuggestion(s.subtitle);
                    flow.updateEventData({
                      venue_name: suggestionTitle || s.value,
                      venue_city: cityCandidate || flow.eventData.venue_city || null,
                    });
                  }}
                  fetchSuggestions={fetchVenueAutocompleteSuggestions}
                  placeholder="Venue name"
                  class="event-page-venue-input"
                />
                <Show when={flow.eventData.venue_city}>
                  <span class="event-page-venue-city">{flow.eventData.venue_city}</span>
                </Show>
              </div>

              {/* Event type */}
              <input
                type="text"
                class="event-page-event-type-input"
                style={{ width: `${Math.max((flow.eventData.event_type?.length ?? 10) + 2, 10)}ch` }}
                placeholder="Event type"
                value={flow.eventData.event_type ?? ''}
                onInput={(e) =>
                  flow.updateEventData({ event_type: e.currentTarget.value || null })
                }
              />

              {/* Tags */}
              <div class="event-page-tags">
                <TagEditor
                  tags={() => flow.eventData.tags}
                  onAdd={(tag) => flow.updateEventData({ tags: [...flow.eventData.tags, tag] })}
                  onRemove={(tag) => flow.updateEventData({ tags: flow.eventData.tags.filter((t) => t !== tag) })}
                />
              </div>

              {/* Description */}
              <ContentEditableField
                class="event-page-description event-page-editable"
                placeholder="Add event description..."
                ref={(el) => {
                  createEffect(() => {
                    const val = flow.eventData.description ?? '';
                    if (document.activeElement !== el) el.textContent = val;
                  });
                }}
                onInput={(text) =>
                  flow.updateEventData({ description: text })
                }
                onCommit={(text) =>
                  flow.updateEventData({ description: text.trim() || null })
                }
              />

              {/* Pricing */}
              <PricingEditor
                pricing={() => flow.eventData.pricing ?? { }}
                onUpdate={(p) => flow.updateEventData({ pricing: { ...p, amount: typeof p.amount === 'string' ? parseFloat(p.amount) || null : p.amount } })}
              />

              {/* Ticketing URL */}
              <input
                type="url"
                class="event-page-ticketing-underline"
                placeholder="Ticketing URL (e.g. eventbrite.com)"
                value={flow.eventData.ticketing_url ?? ''}
                onInput={(e) =>
                  flow.updateEventData({ ticketing_url: e.currentTarget.value || null })
                }
              />

              {actionBar('inline')}
            </div>
          </div>
        </div>

        {/* Content below the fold */}
        <div class="event-page-bound event-page-content-inner">
          <div class="event-page-main">
            {/* About this event */}
            <div class="event-page-section">
              <span class="event-page-section-label">About this event</span>
              <div class="event-page-section-body event-page-about-prose">
                <ContentEditableField
                  class="event-page-about-editor event-page-editable"
                  placeholder="Add more details about this event..."
                  ref={(el) => {
                    createEffect(() => {
                      const val = flow.eventData.description_paragraphs.join('\n\n');
                      if (document.activeElement !== el) el.textContent = val;
                    });
                  }}
                  onInput={(text) => {
                    const paragraphs = text.trim()
                      .split(/\n\s*\n/)
                      .map((p: string) => p.trim())
                      .filter(Boolean);
                    flow.updateEventData({ description_paragraphs: paragraphs });
                  }}
                  onCommit={(text) => {
                    const paragraphs = text.trim()
                      .split(/\n\s*\n/)
                      .map((p: string) => p.trim())
                      .filter(Boolean);
                    flow.updateEventData({ description_paragraphs: paragraphs });
                  }}
                />
                <For each={flow.eventData.embed_urls ?? []}>
                  {(embed, index) => (
                    <EditableEmbed
                      url={embed.url}
                      index={index()}
                      onDelete={(idx) => {
                        const next = (flow.eventData.embed_urls ?? []).filter((_, i) => i !== idx);
                        flow.updateEventData({ embed_urls: next });
                      }}
                      onChange={(idx, newUrl) => {
                        const resolved = resolveToEmbedUrl(newUrl);
                        if (!resolved) return 'Not a valid Spotify, SoundCloud, or YouTube URL';
                        const next = (flow.eventData.embed_urls ?? []).map((entry, i) =>
                          i === idx ? { ...entry, ...resolved } : entry,
                        );
                        flow.updateEventData({ embed_urls: next });
                        return null;
                      }}
                    />
                  )}
                </For>
              </div>
            </div>

            {/* Program */}
            <div class="event-page-section">
              <span class="event-page-section-label">Program</span>
              <div class="event-page-section-body">
                <ContentEditableField
                  class="event-page-about-editor event-page-editable"
                  placeholder="Add performers and lineup details..."
                  ref={(el) => {
                    createEffect(() => {
                      const val = flow.eventData.lineup_text ?? '';
                      if (document.activeElement !== el) el.textContent = val;
                    });
                  }}
                  onCommit={(text) => {
                    flow.updateEventData({ lineup_text: text.trim() || null });
                  }}
                />
              </div>
            </div>

            {/* People & Places */}
            <div class="event-page-section">
              <div class="event-page-section-header-row">
                <span class="event-page-section-label">People & Places</span>
                <button
                  type="button"
                  class="event-page-add-entity-btn"
                  onClick={() => setCreatingEntity(true)}
                >
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" width="14" height="14">
                    <line x1="12" y1="5" x2="12" y2="19" />
                    <line x1="5" y1="12" x2="19" y2="12" />
                  </svg>
                  <span>Add</span>
                </button>
              </div>
              <div class="event-page-entities">
                <For each={flow.eventData.entities ?? []}>
                  {(entity, idx) => (
                    <EntityRow
                      entity={entity}
                      onClick={() => setEntitySheetIndex(idx())}
                      onRemove={() => {
                        const entities = [...(flow.eventData.entities ?? [])];
                        entities.splice(idx(), 1);
                        flow.updateEventData({ entities });
                      }}
                    />
                  )}
                </For>
              </div>
            </div>
          </div>
        </div>

        <DraftAutosaveBadge
          saving={flow.saving()}
          hasUnsavedChanges={flow.hasDraftChanges()}
          lastSavedLabel={flow.formatLastSaved()}
        />

        <CropDialog
          open={crop.showCropDialog()}
          onOpenChange={crop.setShowCropDialog}
          imageUrl={crop.pendingCropUrl()}
          onCropApplied={crop.handleCropApplied}
        />

        <DraftEntityOverlays
          entities={flow.eventData.entities ?? []}
          creating={creatingEntity()}
          editIndex={entitySheetIndex()}
          onCreateSave={(entity) => {
            const current = flow.eventData.entities ?? [];
            flow.updateEventData({ entities: [...current, entity] });
            setCreatingEntity(false);
          }}
          onCreateClose={() => setCreatingEntity(false)}
          onEditSave={(idx, updated) => {
            const entities = [...(flow.eventData.entities ?? [])];
            entities[idx] = updated;
            flow.updateEventData({ entities });
            setEntitySheetIndex(null);
          }}
          onEditRemove={(idx) => {
            const entities = [...(flow.eventData.entities ?? [])];
            entities.splice(idx, 1);
            flow.updateEventData({ entities });
            setEntitySheetIndex(null);
          }}
          onEditClose={() => setEntitySheetIndex(null)}
        />

        {actionBar('mobile')}

        <Footer />

        {/* Full-size media lightbox — shared image/video renderer. */}
        <MediaLightbox
          src={lightbox.lightboxSrc() ?? null}
          mediaType={primaryMedia()?.mediaType}
          alt="Full-size poster"
          closing={lightbox.lightboxClosing()}
          onClose={lightbox.closeLightbox}
        />
      </div>
    </AuthGuard>
  );
}

export default DraftEventPage;
