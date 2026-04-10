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
import DropZone from '@/components/publish/DropZone';
import MediaThumbnailGallery from '@/components/publish/MediaThumbnailGallery';
import CropDialog from '@/components/publish/CropDialog';
import { AutocompleteInput, type AutocompleteSuggestion } from '@/components/ui';
import { useCropOnAdd } from '@/hooks/useCropOnAdd';
import { useLightbox } from '@/hooks/useLightbox';
import { usePageTitle } from '@/hooks/usePageTitle';
import { fetchVenueSuggestions, type VenueSuggestion } from '@/lib/api';
import {
  toDatetimeLocalValue,
  fromDatetimeLocalValue,
} from '@/utils/date';
import { CURRENCY_SYMBOLS } from '@/utils/pricing';
import { useCreateDraftState } from './useCreateDraftState';
import type { EventPricing } from './eventDraftTypes';
import EntitySheet from '@/components/publish/EntitySheet';

// ---- Inline helpers (duplicated from EventPage to avoid modifying it) ----

function LocationIcon(props: { class?: string }) {
  return (
    <svg
      class={props.class}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="2"
      stroke-linecap="round"
      stroke-linejoin="round"
    >
      <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0118 0z" />
      <circle cx="12" cy="10" r="3" />
    </svg>
  );
}

function handlePlainTextPaste(e: ClipboardEvent) {
  e.preventDefault();
  const text = e.clipboardData?.getData('text/plain') ?? '';
  if (!text) return;
  const sel = window.getSelection();
  if (!sel?.rangeCount) return;
  const range = sel.getRangeAt(0);
  range.deleteContents();
  range.insertNode(document.createTextNode(text));
  range.collapse(false);
  sel.removeAllRanges();
  sel.addRange(range);
  (e.target as HTMLElement)?.dispatchEvent(
    new Event('input', { bubbles: true }),
  );
}

function handlePlainTextDrop(e: DragEvent) {
  if (e.dataTransfer?.types.includes('Files')) {
    e.preventDefault();
  }
}

// ---- PricingEditor (duplicated from EventPage lines 431-488) ----

function DraftPricingEditor(props: {
  pricing: EventPricing | null | undefined;
  onUpdate: (p: EventPricing) => void;
}) {
  const current = (): EventPricing => props.pricing ?? {};
  const isFree = () => current().free === true;

  return (
    <div class="event-page-pricing-editor">
      <label class="event-page-pricing-toggle">
        <input
          type="checkbox"
          checked={isFree()}
          onChange={(e) => {
            if (e.currentTarget.checked) {
              props.onUpdate({ free: true });
            } else {
              props.onUpdate({ ...current(), free: false });
            }
          }}
        />
        <span>Free event</span>
      </label>
      <Show when={!isFree()}>
        <div class="event-page-pricing-fields">
          <input
            type="number"
            class="event-page-pricing-input"
            placeholder="Price"
            min="0"
            step="0.01"
            value={
              current().amount !== undefined && current().amount !== null
                ? String(current().amount)
                : ''
            }
            onInput={(e) => {
              const val = e.currentTarget.value;
              const amount = val ? Number(val) : undefined;
              props.onUpdate({ ...current(), amount: amount ?? null, free: false });
            }}
          />
          <select
            class="event-page-pricing-currency"
            value={current().currency ?? 'EUR'}
            onChange={(e) =>
              props.onUpdate({ ...current(), currency: e.currentTarget.value })
            }
          >
            <For each={Object.keys(CURRENCY_SYMBOLS)}>
              {(code) => <option value={code}>{code}</option>}
            </For>
          </select>
        </div>
      </Show>
    </div>
  );
}

// ---- Venue autocomplete helpers (ported from CreateDraftForm) ----

function buildVenueSuggestion(s: VenueSuggestion): AutocompleteSuggestion {
  const name = s.name?.trim() ?? '';
  const address = s.address?.trim() ?? '';
  const title = name || address || s.label;
  const subtitle = name && address ? address : undefined;
  return {
    value: name || address || s.label,
    title,
    subtitle,
    placeId: s.place_id ?? undefined,
    mapsUrl: s.google_maps_uri ?? undefined,
  };
}

async function fetchSuggestions(query: string): Promise<AutocompleteSuggestion[]> {
  try {
    const results = await fetchVenueSuggestions(query);
    return results.map(buildVenueSuggestion);
  } catch {
    return [];
  }
}

// ---- Main component ----

function DraftEventPage() {
  const navigate = useNavigate();
  const flow = useCreateDraftState();
  usePageTitle(() => flow.flowState().draftId ? 'Edit draft' : 'New draft');

  const [addingTag, setAddingTag] = createSignal(false);
  const [entitySheetIndex, setEntitySheetIndex] = createSignal<number | null>(null);
  const [creatingEntity, setCreatingEntity] = createSignal(false);
  const crop = useCropOnAdd(flow.handleFilesAdded);
  const lightbox = useLightbox();

  // ---- DateTime helpers ----

  const startVal = () => {
    const ranges = flow.eventData.event_datetime_ranges;
    return ranges.length > 0 ? ranges[0].start : null;
  };
  const endVal = () => {
    const ranges = flow.eventData.event_datetime_ranges;
    return ranges.length > 0 ? (ranges[0].stop ?? null) : null;
  };
  const hasEnd = () => endVal() !== null;

  const updateStart = (val: string | null) => {
    const end = endVal();
    if (!val) {
      flow.updateEventData({ event_datetime_ranges: [] });
      return;
    }
    flow.updateEventData({
      event_datetime_ranges: [{ start: val, stop: end }],
    });
  };
  const updateEnd = (val: string | null) => {
    const start = startVal();
    if (!start) return;
    flow.updateEventData({
      event_datetime_ranges: [{ start, stop: val }],
    });
  };
  const addEndDate = () => {
    const start = startVal();
    if (!start) return;
    flow.updateEventData({
      event_datetime_ranges: [{ start, stop: start }],
    });
  };
  const removeEndDate = () => {
    const start = startVal();
    flow.updateEventData({
      event_datetime_ranges: start ? [{ start, stop: null }] : [],
    });
  };

  // Primary media for poster area
  const primaryMedia = () => {
    const media = flow.mediaState().media;
    return media.find((m) => m.isPrimary) ?? media[0] ?? null;
  };
  const primaryPreview = () => primaryMedia()?.previewUrl ?? null;

  // Build CSS for crop framing (poster has overflow:clip)
  const cropStyle = (): Record<string, string> => {
    const media = primaryMedia();
    const crop = media?.cropData;
    if (!crop) return { width: '100%', height: '100%', 'object-fit': 'cover' };

    // Scale image so the crop region fills the container
    const wPct = (crop.naturalWidth / crop.width) * 100;
    const hPct = (crop.naturalHeight / crop.height) * 100;
    const xPct = (crop.x / crop.width) * 100;
    const yPct = (crop.y / crop.height) * 100;

    return {
      position: 'absolute',
      width: `${wPct}%`,
      height: `${hPct}%`,
      left: `${-xPct}%`,
      top: `${-yPct}%`,
    };
  };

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
                    datetime={startVal()}
                    datetimes={startVal() ? [startVal()!] : null}
                    showTba={true}
                  />
                </div>
                <div class="event-page-datetime-edit-fields">
                  <div class="event-page-datetime-edit-row">
                    <input
                      type="datetime-local"
                      class="event-page-datetime-input"
                      value={toDatetimeLocalValue(startVal())}
                      onInput={(e) =>
                        updateStart(fromDatetimeLocalValue(e.currentTarget.value))
                      }
                    />
                  </div>
                  <Show
                    when={hasEnd()}
                    fallback={
                      <button
                        type="button"
                        class="event-page-datetime-add-end"
                        onClick={addEndDate}
                      >
                        + End date
                      </button>
                    }
                  >
                    <div class="event-page-datetime-edit-row">
                      <input
                        type="datetime-local"
                        class="event-page-datetime-input"
                        value={toDatetimeLocalValue(endVal())}
                        onInput={(e) =>
                          updateEnd(fromDatetimeLocalValue(e.currentTarget.value))
                        }
                      />
                      <button
                        type="button"
                        class="event-page-datetime-remove-end"
                        onClick={removeEndDate}
                        aria-label="Remove end date"
                      >
                        &times;
                      </button>
                    </div>
                  </Show>
                </div>
              </div>

              {/* Status flags */}
              <div class="event-page-status-flags">
                <button
                  type="button"
                  class="event-page-status-toggle"
                  classList={{ active: flow.eventData.is_cancelled }}
                  onClick={() =>
                    flow.updateEventData({ is_cancelled: !flow.eventData.is_cancelled })
                  }
                >
                  Cancelled
                </button>
                <button
                  type="button"
                  class="event-page-status-toggle"
                  classList={{ active: flow.eventData.is_sold_out }}
                  onClick={() =>
                    flow.updateEventData({ is_sold_out: !flow.eventData.is_sold_out })
                  }
                >
                  Sold Out
                </button>
                <button
                  type="button"
                  class="event-page-status-toggle"
                  classList={{ active: flow.eventData.is_postponed }}
                  onClick={() =>
                    flow.updateEventData({ is_postponed: !flow.eventData.is_postponed })
                  }
                >
                  Postponed
                </button>
              </div>

              {/* Title */}
              <h1
                class="event-page-title event-page-editable"
                contentEditable={true}
                data-placeholder="Event title"
                ref={(el) => {
                  createEffect(() => {
                    const val = flow.eventData.title || '';
                    if (document.activeElement !== el) el.textContent = val;
                  });
                }}
                onPaste={handlePlainTextPaste}
                onDrop={handlePlainTextDrop}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    e.preventDefault();
                    e.currentTarget.blur();
                  }
                }}
                onBlur={(e) =>
                  flow.updateEventData({ title: e.currentTarget.textContent ?? '' })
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
                    const subtitle = s.subtitle?.trim() ?? '';
                    const cityCandidate = subtitle.split(',').slice(-2, -1)[0]?.trim();
                    flow.updateEventData({
                      venue_name: suggestionTitle || s.value,
                      venue_city: cityCandidate || flow.eventData.venue_city || null,
                    });
                  }}
                  fetchSuggestions={fetchSuggestions}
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
                <For each={flow.eventData.tags}>
                  {(tag) => (
                    <span class="event-page-tag event-page-tag--editable">
                      {tag}
                      <button
                        type="button"
                        class="event-page-tag-remove"
                        onClick={() =>
                          flow.updateEventData({
                            tags: flow.eventData.tags.filter((t) => t !== tag),
                          })
                        }
                      >
                        &times;
                      </button>
                    </span>
                  )}
                </For>
                <Show
                  when={addingTag()}
                  fallback={
                    <button
                      type="button"
                      class="event-page-tag event-page-tag--add"
                      onClick={() => setAddingTag(true)}
                    >
                      + Add tag
                    </button>
                  }
                >
                  <form
                    class="event-page-tag-form"
                    onSubmit={(e) => {
                      e.preventDefault();
                      const value = (
                        new FormData(e.currentTarget).get('tag') as string
                      )?.trim();
                      if (value)
                        flow.updateEventData({ tags: [...flow.eventData.tags, value] });
                      setAddingTag(false);
                    }}
                  >
                    <input
                      name="tag"
                      type="text"
                      class="event-page-tag-input"
                      placeholder="Add tag…"
                      autofocus
                      onKeyDown={(e) => {
                        if (e.key === 'Escape') {
                          e.preventDefault();
                          setAddingTag(false);
                        }
                      }}
                      onBlur={() => setAddingTag(false)}
                    />
                  </form>
                </Show>
              </div>

              {/* Description */}
              <div
                class="event-page-description event-page-editable"
                contentEditable={true}
                data-placeholder="Add event description..."
                ref={(el) => {
                  createEffect(() => {
                    const val = flow.eventData.description ?? '';
                    if (document.activeElement !== el) el.textContent = val;
                  });
                }}
                onPaste={handlePlainTextPaste}
                onDrop={handlePlainTextDrop}
                onInput={(e) =>
                  flow.updateEventData({ description: e.currentTarget.innerText })
                }
                onBlur={(e) =>
                  flow.updateEventData({ description: e.currentTarget.innerText.trim() || null })
                }
              />

              {/* Pricing */}
              <DraftPricingEditor
                pricing={flow.eventData.pricing ?? null}
                onUpdate={(p) => flow.updateEventData({ pricing: p })}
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

              {/* Actions */}
              <div class="event-page-actions">
                <div class="event-page-edit-actions">
                  {/* Rejection banner */}
                  <Show when={flow.flowState().rejection}>
                    <div class="event-page-save-error" style={{ width: '100%' }}>
                      <div style={{
                        'border-radius': '8px',
                        border: '1px solid #C9302C',
                        background: '#FFF5F5',
                        padding: '8px 12px',
                        'font-family': 'var(--font-mono)',
                        'font-size': '12px',
                        color: '#5A1F1F',
                      }}>
                        Publish was rejected ({flow.flowState().rejection?.reason}).
                        <Show when={flow.flowState().rejection?.explanation}>
                          <div style={{ 'margin-top': '4px' }}>
                            {flow.flowState().rejection?.explanation}
                          </div>
                        </Show>
                      </div>
                    </div>
                  </Show>
                  <button
                    type="button"
                    class="event-page-btn-primary"
                    disabled={!flow.canPublish() || flow.flowState().publishing}
                    onClick={() => void flow.handlePublish()}
                  >
                    {flow.flowState().publishing ? 'Publishing…' : 'Publish'}
                  </button>
                  <button
                    type="button"
                    class="event-page-btn-secondary"
                    onClick={flow.handleCancel}
                  >
                    <span>Cancel</span>
                  </button>
                </div>
              </div>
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
                <div
                  class="event-page-about-editor event-page-editable"
                  contentEditable={true}
                  data-placeholder="Add more details about this event..."
                  ref={(el) => {
                    createEffect(() => {
                      const val = flow.eventData.description_paragraphs.join('\n\n');
                      if (document.activeElement !== el) el.textContent = val;
                    });
                  }}
                  onPaste={handlePlainTextPaste}
                  onDrop={handlePlainTextDrop}
                  onInput={(e) => {
                    const text = e.currentTarget.innerText.trim();
                    const paragraphs = text
                      .split(/\n\s*\n/)
                      .map((p: string) => p.trim())
                      .filter(Boolean);
                    flow.updateEventData({ description_paragraphs: paragraphs });
                  }}
                  onBlur={(e) => {
                    const text = e.currentTarget.innerText.trim();
                    const paragraphs = text
                      .split(/\n\s*\n/)
                      .map((p: string) => p.trim())
                      .filter(Boolean);
                    flow.updateEventData({ description_paragraphs: paragraphs });
                  }}
                />
              </div>
            </div>

            {/* Program */}
            <div class="event-page-section">
              <span class="event-page-section-label">Program</span>
              <div class="event-page-section-body">
                <div
                  class="event-page-about-editor event-page-editable"
                  contentEditable={true}
                  data-placeholder="Add performers and lineup details..."
                  ref={(el) => {
                    createEffect(() => {
                      const val = flow.eventData.lineup_text ?? '';
                      if (document.activeElement !== el) el.textContent = val;
                    });
                  }}
                  onPaste={handlePlainTextPaste}
                  onDrop={handlePlainTextDrop}
                  onBlur={(e) => {
                    const text = e.currentTarget.innerText.trim();
                    flow.updateEventData({ lineup_text: text || null });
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
                    <div class="event-page-entity-row-wrapper">
                      <div
                        class="event-page-entity-row"
                        onClick={() => setEntitySheetIndex(idx())}
                      >
                        <div class="event-page-entity-avatar">
                          {entity.name ? entity.name.charAt(0).toUpperCase() : '?'}
                        </div>
                        <div class="event-page-entity-info">
                          <div class="event-page-entity-name-row">
                            <span class="event-page-entity-name">{entity.name || 'Unnamed'}</span>
                            <Show when={entity.entity_type}>
                              <span class="event-page-entity-type">{entity.entity_type}</span>
                            </Show>
                          </div>
                          <Show when={entity.description}>
                            <span class="event-page-entity-subtitle">{entity.description}</span>
                          </Show>
                        </div>
                        <div class="event-page-entity-chevron">
                          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                            <polyline points="9 18 15 12 9 6" />
                          </svg>
                        </div>
                      </div>
                    </div>
                  )}
                </For>
              </div>
            </div>
          </div>
        </div>

        {/* Autosave indicator */}
        <Show when={flow.saving() || flow.hasDraftChanges() || flow.formatLastSaved()}>
          <div style={{
            position: 'fixed',
            bottom: '16px',
            right: '16px',
            display: 'flex',
            'align-items': 'center',
            gap: '6px',
            padding: '6px 12px',
            'border-radius': '8px',
            background: 'rgba(31,24,20,0.85)',
            'font-family': 'var(--font-mono)',
            'font-size': '11px',
            color: 'white',
            'z-index': '50',
          }}>
            <Show when={flow.saving()}>
              <span style={{ width: '6px', height: '6px', 'border-radius': '50%', background: '#4ECDC4', animation: 'pulse 1.5s infinite' }} />
              Saving…
            </Show>
            <Show when={!flow.saving() && flow.hasDraftChanges()}>
              <span style={{ width: '6px', height: '6px', 'border-radius': '50%', background: '#F7B955' }} />
              Unsaved
            </Show>
            <Show when={!flow.saving() && !flow.hasDraftChanges() && Boolean(flow.formatLastSaved())}>
              <span style={{ width: '6px', height: '6px', 'border-radius': '50%', background: '#4ECDC4' }} />
              Saved {flow.formatLastSaved()}
            </Show>
          </div>
        </Show>

        <CropDialog
          open={crop.showCropDialog()}
          onOpenChange={crop.setShowCropDialog}
          imageUrl={crop.pendingCropUrl()}
          onCropApplied={crop.handleCropApplied}
        />

        {/* Entity sheet overlay — create mode */}
        <Show when={creatingEntity()}>
          <EntitySheet
            mode="create"
            onSave={(entity) => {
              const current = flow.eventData.entities ?? [];
              flow.updateEventData({ entities: [...current, entity] });
              setCreatingEntity(false);
            }}
            onClose={() => setCreatingEntity(false)}
          />
        </Show>

        {/* Entity sheet overlay — edit mode */}
        <Show when={entitySheetIndex() != null}>
          {(() => {
            const idx = entitySheetIndex()!;
            const entity = (flow.eventData.entities ?? [])[idx];
            if (!entity) return null;
            return (
              <EntitySheet
                mode="edit"
                entity={entity}
                onSave={(updated) => {
                  const entities = [...(flow.eventData.entities ?? [])];
                  entities[idx] = updated;
                  flow.updateEventData({ entities });
                  setEntitySheetIndex(null);
                }}
                onRemove={() => {
                  const entities = [...(flow.eventData.entities ?? [])];
                  entities.splice(idx, 1);
                  flow.updateEventData({ entities });
                  setEntitySheetIndex(null);
                }}
                onClose={() => setEntitySheetIndex(null)}
              />
            );
          })()}
        </Show>

        <Footer />

        {/* Full-size media lightbox */}
        <Show when={lightbox.lightboxSrc()}>
          {(src) => (
            <div
              class={`image-lightbox${lightbox.lightboxClosing() ? ' image-lightbox--closing' : ''}`}
              onClick={lightbox.closeLightbox}
            >
              <Show
                when={primaryMedia()?.mediaType === 'video'}
                fallback={
                  <img
                    src={src()}
                    alt="Full-size poster"
                    class={`image-lightbox-img${lightbox.lightboxClosing() ? ' image-lightbox-img--closing' : ''}`}
                  />
                }
              >
                <video
                  src={src()}
                  class={`image-lightbox-img${lightbox.lightboxClosing() ? ' image-lightbox-img--closing' : ''}`}
                  controls
                  autoplay
                  playsinline
                  onClick={(e) => e.stopPropagation()}
                />
              </Show>
            </div>
          )}
        </Show>
      </div>
    </AuthGuard>
  );
}

export default DraftEventPage;
