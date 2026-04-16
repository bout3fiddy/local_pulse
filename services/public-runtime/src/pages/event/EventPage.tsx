import { Show, For, createEffect, createMemo, createSignal } from "solid-js";
import { useParams, useNavigate } from "@solidjs/router";
import type { EventSummary, PosterMedia } from "@/types/event";
import { addEntity, patchEntity, removeEntity } from "@/lib/api/events";

import EntitySheet from "@/components/publish/EntitySheet";
import EntityRow from "@/components/publish/EntityRow";
import { LocationIcon } from "@/components/publish/entityIcons";
import {
  handlePlainTextDrop,
  handlePlainTextPaste,
} from "@/utils/plainTextEditing";
import ContentEditableField from "@/components/editors/ContentEditableField";
import { safeUrl } from "@/utils/url";
import { getAccessToken } from "@/stores/auth";
import { createEventSummaryFromDetail, formatEventType } from "@/utils/event";
import { formatPricingLabel } from "@/utils/pricing";
import type { PricingPayload } from "@/utils/pricing";
import { extractCityFromVenueSuggestion } from "@/utils/venueSuggestion";
import { Header, Footer } from "@/components/layout";
import DateBadge from "@/components/ui/DateBadge";
import EditableEmbed from "@/components/ui/EditableEmbed";
import EmbedIframe from "@/components/ui/EmbedIframe";
import MediaLightbox from "@/components/ui/MediaLightbox";
import ScheduleSummary from "@/components/ui/ScheduleSummary";
import ScheduleRows from "@/components/ui/ScheduleRows";
import TodayBadge from "@/components/ui/TodayBadge";
import { Spinner, AutocompleteInput } from "@/components/ui";
import { createTodayStatus } from "@/hooks/createTodayStatus";
import PosterMediaGallery from "@/components/PosterMediaGallery";
import { shareEventLink } from "@/utils/share";
import CalendarModal from "@/components/CalendarModal";
import LikeButton from "@/components/LikeButton";
import ShareIcon from "@/components/icons/ShareIcon";
import { showError } from "@/lib/toast/runtime";
import { clearEventListCache } from "@/lib/cache/eventListCache";
import { fetchVenueAutocompleteSuggestions } from "@/utils/venueAutocomplete";
import DateTimeRangesEditor from "@/components/editors/DateTimeRangesEditor";
import StatusFlagsEditor from "@/components/editors/StatusFlagsEditor";
import TagEditor from "@/components/editors/TagEditor";
import PricingEditor from "@/components/editors/PricingEditor";
import EditActionBar from "@/components/publish/EditActionBar";
import MediaThumbnailGallery from "@/components/publish/MediaThumbnailGallery";
import CropDialog from "@/components/publish/CropDialog";
import DropZone from "@/components/publish/DropZone";
import { useMediaEditState } from "@/components/MediaEditModal/useMediaEditState";
import { useCropOnAdd } from "@/hooks/useCropOnAdd";
import { useLightbox } from "@/hooks/useLightbox";
import { usePageTitle } from "@/hooks/usePageTitle";
import { renderInlineMarkdown } from "./richText";
import { extractEmbedUrls } from "@/lib/embeds";

import { useEventPageEditSession } from "./useEditSession";
import { useEventPageDetail } from "./useEventPageDetail";
import { useEventPageSimilar } from "./useEventPageSimilar";
import { useEventPageEmbedDraft } from "./useEventPageEmbedDraft";
import EventPageSidebar from "./EventPageSidebar";
import EventPageEmpty, { InfoSkeleton } from "./EventPageEmpty";
import EventPagePreviewBar from "./EventPagePreviewBar";
import {
  buildGoogleMapsSearchUrl,
  buildPosterMediaSeed,
  collectEventTags,
  extractAboutParagraphs,
  isEventPreviewMode,
  mediaItemToUpload,
} from "./eventPageUtils";

function EventPage() {
  const params = useParams<{
    eventSlug: string;
    citySlug?: string;
    posterId?: string;
  }>();
  const navigate = useNavigate();

  // Data fetching — detail + canEdit live in `useEventPageDetail`.
  const { detail, refetchDetail, canEdit, setSkipCache, fetchError } =
    useEventPageDetail(params);

  const [showCalendarModal, setShowCalendarModal] = createSignal(false);
  const [scheduleExpanded, setScheduleExpanded] = createSignal(false);
  const lightbox = useLightbox();
  let originalTitleRef = "";

  usePageTitle(() => detail()?.event.title);

  const eventSummary = createMemo<EventSummary | null>(() => {
    const d = detail();
    return d ? createEventSummaryFromDetail(d) : null;
  });

  const isToday = createTodayStatus(() => eventSummary());

  const handleShare = () => {
    const summary = eventSummary();
    if (summary) void shareEventLink(summary);
  };

  function resetEditState() {
    embedDraft.resetDraft();
    crop.reset();
  }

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

  editSession.registerPreSaveHook(async () => {
    if (inlineMedia.dirty()) {
      const commit = inlineMedia.createCommitFn();
      await commit();
    }
  });

  // Navigation can skip the explicit Cancel path, so reset embed-draft
  // state whenever the session exits edit mode by any means.
  createEffect(() => {
    if (editSession.isEditing()) return;
    embedDraft.resetDraft();
  });

  // Entity sheet state
  const [entitySheetIndex, setEntitySheetIndex] = createSignal<number | null>(null);
  const [creatingEntity, setCreatingEntity] = createSignal(false);
  const localEntities = createMemo(() => detail()?.entities ?? []);

  // Resolved fields from structured EventDetail — no PulseScript
  const title = createMemo(() => {
    const draftTitle = editSession.draft().title;
    if (editSession.isEditing() && draftTitle !== undefined) return draftTitle;
    return detail()?.event.title ?? "";
  });
  const posterUrl = createMemo(() => detail()?.poster_url ?? "");

  // `buildPosterMediaSeed` synthesises a one-item collection from the legacy
  // top-level `poster_url` — only used when the backend has no `poster_media`
  // rows for this poster yet.
  const posterMedia = createMemo<PosterMedia[]>(() => {
    const media = detail()?.poster_media ?? [];
    if (media.length > 0) return media;
    const seed = buildPosterMediaSeed({
      posterId: detail()?.poster.poster_id ?? null,
      posterUrl: posterUrl(),
      existingMedia: media,
    });
    return seed ? [seed] : [];
  });

  const inlineMedia = useMediaEditState({
    posterId: () => detail()?.poster.poster_id ?? "",
    media: posterMedia,
  });

  // (Re)init inline media when entering edit mode; reset on exit
  createEffect(() => {
    if (editSession.isEditing()) {
      inlineMedia.initFromProps();
    } else {
      inlineMedia.reset();
    }
  });

  /** Gallery items adapted for MediaThumbnailGallery */
  const inlineMediaItems = createMemo(() =>
    inlineMedia.items().map(mediaItemToUpload),
  );

  /** Primary media item for poster rendering in edit mode */
  const editPrimaryMedia = createMemo(() => {
    const items = inlineMedia.items();
    return items.find((m) => m.is_primary) ?? items[0] ?? null;
  });

  const crop = useCropOnAdd((files) => {
    for (const f of files) inlineMedia.addFile(f);
    editSession.markDirty();
  });
  const datetime = createMemo(() => detail()?.event.event_datetime ?? null);
  const datetimes = createMemo(() => detail()?.event.event_datetimes ?? null);
  const detailRanges = createMemo(() => detail()?.event.event_datetime_ranges ?? null);

  /**
   * Canonical ranges for edit/display: prefers draft edits, falls back to API
   * ranges, and synthesises ranges from the legacy event_datetime /
   * event_datetimes fields so legacy events still open in the range editor.
   */
  const effectiveRanges = createMemo<Array<{ start: string; stop?: string | null }>>(() => {
    const draftRanges = editSession.draft().event_datetime_ranges;
    if (draftRanges !== undefined) return draftRanges ?? [];
    const api = detailRanges();
    if (api && api.length > 0) return api;
    const dts = datetimes();
    if (dts && dts.length > 0) return dts.map((start) => ({ start }));
    const dt = datetime();
    if (dt) return [{ start: dt }];
    return [];
  });

  // Draft-aware date memos — prefer draft ranges (then legacy flat fields)
  // when editing, for instant DateBadge feedback.
  const effectiveDatetimes = createMemo<string[] | null>(() => {
    if (!editSession.isEditing()) return datetimes();
    const draftRanges = editSession.draft().event_datetime_ranges;
    if (draftRanges !== undefined) {
      return draftRanges && draftRanges.length > 0
        ? draftRanges.map((r) => r.start).filter((s): s is string => !!s)
        : null;
    }
    const draftDts = editSession.draft().event_datetimes;
    if (draftDts !== undefined) return draftDts;
    const draftDt = editSession.draft().event_datetime;
    if (draftDt !== undefined) return draftDt ? [draftDt] : null;
    return datetimes();
  });
  const effectiveDatetime = createMemo<string | null>(() => {
    if (!editSession.isEditing()) return datetime();
    const draftRanges = editSession.draft().event_datetime_ranges;
    if (draftRanges !== undefined) return draftRanges?.[0]?.start ?? null;
    const draftDts = editSession.draft().event_datetimes;
    if (draftDts !== undefined) return draftDts?.[0] ?? null;
    const draftDt = editSession.draft().event_datetime;
    if (draftDt !== undefined) return draftDt;
    return datetime();
  });

  const venueMapsUrl = createMemo(() => {
    const summary = eventSummary();
    const directUrl = summary?.venue_maps_url ?? detail()?.venue_maps_url;
    if (directUrl) return directUrl;
    if (!summary?.venue_name) return null;
    return buildGoogleMapsSearchUrl(summary.venue_name, venueCity());
  });
  const ticketingUrl = createMemo(() =>
    safeUrl(detail()?.poster?.ticketing_url ?? ""),
  );
  const pricingLabel = createMemo(() =>
    formatPricingLabel(detail()?.event.pricing as PricingPayload | null | undefined),
  );
  const tags = createMemo(() => (detail() ? collectEventTags(detail()!) : []));
  const currentEventType = createMemo(
    () =>
      editSession.draft().event_type ??
      detail()?.event.event_type ??
      null,
  );
  const editableTags = createMemo(
    () =>
      editSession.draft().tags ??
      detail()?.event.tags ??
      [],
  );
  const hasStatusFlags = createMemo(() => {
    const d = detail();
    return (
      editSession.isEditing() ||
      !!d?.event.is_cancelled ||
      !!d?.event.is_sold_out ||
      !!d?.event.is_postponed
    );
  });
  // Draft-aware venue memos — prefer draft values when editing so the UI
  // updates immediately after selecting a venue autocomplete suggestion.
  const venueName = createMemo(() => {
    if (editSession.isEditing()) {
      const draftName = editSession.draft().venue_name;
      if (draftName !== undefined) return draftName;
    }
    return eventSummary()?.venue_name ?? null;
  });
  const venueCity = createMemo(() => {
    if (editSession.isEditing()) {
      const draftCity = editSession.draft().venue_city;
      if (draftCity !== undefined) return draftCity;
    }
    const s = eventSummary();
    if (s?.venue_city) return s.venue_city;
    // Use city slug from URL (clean, no postal codes) — convert hyphens to spaces and title-case
    if (params.citySlug) {
      return params.citySlug
        .split("-")
        .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
        .join(" ");
    }
    return null;
  });
  const aboutParagraphs = createMemo(() =>
    detail() ? extractAboutParagraphs(detail()!) : [],
  );
  const embedUrls = createMemo(() =>
    detail() ? extractEmbedUrls(detail()!) : [],
  );

  // ---- Embed edit helpers ----
  // Transient list of currently-displayed embeds while the user is editing.
  // The hook owns the signal + merge-back-on-save logic.
  const embedDraft = useEventPageEmbedDraft({
    detail,
    embedUrls,
    onChange: (next) => editSession.updateDraft("embed_urls", next),
  });

  const displayEmbedUrls = createMemo(() => {
    const draft = embedDraft.draftEmbedUrls();
    if (draft !== null) return draft.map((e) => e.url);
    return embedUrls();
  });

  const aboutExtraParagraphs = createMemo(() => {
    const draftParagraphs = editSession.draft().description_paragraphs;
    if (draftParagraphs !== undefined) return draftParagraphs;
    return aboutParagraphs().slice(1);
  });
  const descriptionEditorValue = createMemo(() => {
    const draftDescription = editSession.draft().description;
    if (draftDescription !== undefined) return draftDescription;
    return detail()?.event.description ?? aboutParagraphs()[0] ?? "";
  });

  // "More events" sidebar data lives in its own hook — the resource + the
  // stable-poster-id anchor are isolated together there.
  const { similarEvents, similarMatchedByType } = useEventPageSimilar({
    detail,
    venueCity,
    params,
  });

  const handleBack = () => {
    navigate(isEventPreviewMode(params) ? "/publish" : "/");
  };

  return (
    <div class="event-page">
      <Header
        backLabel={isEventPreviewMode(params) ? "Back to drafts" : "Back to events"}
        onBack={handleBack}
      />

      {/* Hero — only render when loading or data exists */}
      <Show when={detail() || detail.loading}>
        <div class="event-page-hero">
          <div class="event-page-bound event-page-hero-inner">
            <div style={{ display: "flex", "flex-direction": "column", gap: "16px", "flex-shrink": "0" }}>
              <div
                class="event-page-poster"
                style={{ position: "relative" }}
              >
                <Show
                  when={detail()}
                  fallback={
                    <div class="flex items-center justify-center w-full h-full">
                      <Spinner size="md" />
                    </div>
                  }
                >
                  <Show
                    when={editSession.isEditing()}
                    fallback={
                      <PosterMediaGallery
                        media={posterMedia()}
                        fallbackUrl={posterUrl()}
                        title={title()}
                        showNavigation={true}
                        surface="detail"
                        eagerFirstMedia={true}
                        onImageClick={lightbox.openLightbox}
                      />
                    }
                  >
                    <Show
                      when={editPrimaryMedia()}
                      fallback={
                        <DropZone
                          onAddFiles={crop.handleFilesWithCrop}
                          hasMedia={false}
                        />
                      }
                    >
                      {(primary) => (
                        <Show
                          when={primary().media_type === "video"}
                          fallback={
                            <img
                              src={primary().src}
                              alt="Event poster"
                              style={{ width: "100%", height: "100%", "object-fit": "cover" }}
                            />
                          }
                        >
                          <video
                            src={primary().src}
                            style={{ width: "100%", height: "100%", "object-fit": "cover" }}
                            muted
                            autoplay
                            loop
                            playsinline
                          />
                        </Show>
                      )}
                    </Show>
                  </Show>
                </Show>
              </div>
              <Show when={editSession.isEditing() && inlineMediaItems().length > 0}>
                <MediaThumbnailGallery
                  media={inlineMediaItems()}
                  onSetPrimary={(id) => { inlineMedia.setPrimary(id); editSession.markDirty(); }}
                  onRemove={(id) => { inlineMedia.remove(id); editSession.markDirty(); }}
                  onAddFiles={crop.handleFilesWithCrop}
                  onReplace={(id, file) => { inlineMedia.replaceItem(id, file); editSession.markDirty(); }}
                />
              </Show>
            </div>

            <div class="event-page-info">
              <Show when={detail()} fallback={<InfoSkeleton />}>
                {/* Date */}
                <div class="event-page-datetime-group">
                  <Show
                    when={editSession.isEditing()}
                    fallback={
                      <>
                        <div class="event-page-date-badge">
                          <DateBadge
                            datetime={datetime()}
                            datetimes={datetimes()}
                            showTba={true}
                            onClick={() => setShowCalendarModal(true)}
                          />
                        </div>
                        <div class="event-page-datetime-text">
                          <ScheduleSummary
                            ranges={effectiveRanges()}
                            expanded={scheduleExpanded()}
                            onToggle={() => setScheduleExpanded((x) => !x)}
                          />
                        </div>
                      </>
                    }
                  >
                    <div class="event-page-date-badge">
                      <DateBadge
                        datetime={effectiveDatetime()}
                        datetimes={effectiveDatetimes()}
                        showTba={true}
                      />
                    </div>
                    <DateTimeRangesEditor
                      ranges={effectiveRanges}
                      onChange={(ranges) =>
                        editSession.updateDraft("event_datetime_ranges", ranges)
                      }
                    />

                  </Show>
                </div>

                {/* Status flags */}
                <Show when={hasStatusFlags()}>
                  <div class="event-page-status-flags">
                    <Show when={editSession.isEditing()}>
                      <StatusFlagsEditor
                        cancelled={() =>
                          editSession.draft().is_cancelled ??
                          detail()?.event.is_cancelled ??
                          false
                        }
                        soldOut={() =>
                          editSession.draft().is_sold_out ??
                          detail()?.event.is_sold_out ??
                          false
                        }
                        postponed={() =>
                          editSession.draft().is_postponed ??
                          detail()?.event.is_postponed ??
                          false
                        }
                        onToggle={(flag) => {
                          if (flag === "cancelled") {
                            const v = editSession.draft().is_cancelled ?? detail()?.event.is_cancelled ?? false;
                            editSession.updateDraft("is_cancelled", !v);
                          } else if (flag === "soldOut") {
                            const v = editSession.draft().is_sold_out ?? detail()?.event.is_sold_out ?? false;
                            editSession.updateDraft("is_sold_out", !v);
                          } else {
                            const v = editSession.draft().is_postponed ?? detail()?.event.is_postponed ?? false;
                            editSession.updateDraft("is_postponed", !v);
                          }
                        }}
                      />
                    </Show>
                    <Show when={!editSession.isEditing()}>
                      <Show when={detail()?.event.is_cancelled}>
                        <span class="event-page-status-badge event-page-status-badge--cancelled">
                          Cancelled
                        </span>
                      </Show>
                      <Show when={detail()?.event.is_sold_out}>
                        <span class="event-page-status-badge event-page-status-badge--sold-out">
                          Sold Out
                        </span>
                      </Show>
                      <Show when={detail()?.event.is_postponed}>
                        <span class="event-page-status-badge event-page-status-badge--postponed">
                          Postponed
                        </span>
                      </Show>
                    </Show>
                  </div>
                </Show>

                <h1
                  class="event-page-title"
                  contentEditable={editSession.isEditing()}
                  classList={{ "event-page-editable": editSession.isEditing() }}
                  onPaste={handlePlainTextPaste}
                  onDrop={handlePlainTextDrop}
                  onFocus={(e) => {
                    originalTitleRef = e.currentTarget.textContent ?? "";
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      e.currentTarget.blur();
                    }
                    if (e.key === "Escape") {
                      e.preventDefault();
                      e.stopPropagation();
                      e.currentTarget.textContent = originalTitleRef;
                      e.currentTarget.blur();
                    }
                  }}
                  onBlur={(e) => {
                    if (editSession.isEditing())
                      editSession.updateDraft(
                        "title",
                        (e.currentTarget.textContent ?? "").trim(),
                      );
                  }}
                >
                  {title()}
                </h1>

                {/* Venue */}
                <Show when={venueName() || editSession.isEditing()}>
                  <div class="event-page-venue-row">
                    <LocationIcon class="event-page-venue-icon" />
                    <Show
                      when={editSession.isEditing()}
                      fallback={
                        <Show
                          when={venueMapsUrl()}
                          fallback={
                            <>
                              <span class="event-page-venue-name">
                                {venueName()}
                              </span>
                              <Show when={venueCity()}>
                                <span>·</span>
                                <span class="event-page-venue-city">
                                  {venueCity()}
                                </span>
                              </Show>
                            </>
                          }
                        >
                          <a
                            href={venueMapsUrl()!}
                            target="_blank"
                            rel="noopener noreferrer"
                          >
                            <span class="event-page-venue-name">{venueName()}</span>
                          </a>
                          <Show when={venueCity()}>
                            <span class="event-page-venue-city">
                              · {venueCity()}
                            </span>
                          </Show>
                        </Show>
                      }
                    >
                      <AutocompleteInput
                        value={venueName() ?? ""}
                        onValueChange={(value) =>
                          editSession.updateDraft("venue_name", value || null)
                        }
                        onSelectSuggestion={(s) => {
                          const suggestionTitle = (s.title ?? s.value).trim();
                          editSession.updateDraft(
                            "venue_name",
                            suggestionTitle || s.value,
                          );
                          const cityCandidate = extractCityFromVenueSuggestion(s.subtitle);
                          if (cityCandidate) {
                            editSession.updateDraft("venue_city", cityCandidate);
                          }
                        }}
                        fetchSuggestions={fetchVenueAutocompleteSuggestions}
                        placeholder="Venue name"
                        class="event-page-venue-input"
                      />
                      <Show when={venueCity()}>
                        <span class="event-page-venue-city">{venueCity()}</span>
                      </Show>
                    </Show>
                  </div>
                </Show>

                {/* Event type — outer Show hides when no type and not editing */}
                <Show when={currentEventType() || editSession.isEditing()}>
                  <Show
                    when={editSession.isEditing()}
                    fallback={
                      <p class="event-page-event-type">
                        {formatEventType(currentEventType())}
                      </p>
                    }
                  >
                    <input
                      ref={(el) => { el.value = currentEventType() ?? ""; }}
                      type="text"
                      class="event-page-event-type-input"
                      style={{ width: `${Math.max((currentEventType()?.length ?? 10) + 2, 10)}ch` }}
                      placeholder="Event type"
                      onInput={(e) =>
                        editSession.updateDraft(
                          "event_type",
                          e.currentTarget.value || null,
                        )
                      }
                    />
                  </Show>
                </Show>

                {/* Tags */}
                <Show when={tags().length > 0 || editSession.isEditing()}>
                  <div class="event-page-tags">
                    <Show
                      when={editSession.isEditing()}
                      fallback={
                        <For each={tags()}>
                          {(tag) => <span class="event-page-tag">{tag}</span>}
                        </For>
                      }
                    >
                      <TagEditor
                        tags={editableTags}
                        onAdd={(tag) =>
                          editSession.updateDraft("tags", [
                            ...editableTags(),
                            tag,
                          ])
                        }
                        onRemove={(tag) =>
                          editSession.updateDraft(
                            "tags",
                            editableTags().filter((t) => t !== tag),
                          )
                        }
                      />
                    </Show>
                  </div>
                </Show>

                {/* Schedule rows — flat list below tags for multi-day / cluster shapes */}
                <Show when={!editSession.isEditing()}>
                  <ScheduleRows
                    ranges={effectiveRanges()}
                    expanded={scheduleExpanded()}
                  />
                </Show>

                {/* Description (first paragraph from about text) — editable in-place in edit mode */}
                <Show
                  when={editSession.isEditing()}
                  fallback={
                    <Show when={aboutParagraphs().length > 0 || isToday()}>
                      <p
                        class="event-page-description"
                      >
                        <Show when={isToday()}>
                          <TodayBadge />
                        </Show>
                        <Show when={aboutParagraphs().length > 0}>
                          <span
                            innerHTML={renderInlineMarkdown(
                              aboutParagraphs()[0],
                            )}
                          />
                        </Show>
                      </p>
                    </Show>
                  }
                >
                  <ContentEditableField
                    ref={(el) => {
                      el.innerText = descriptionEditorValue();
                    }}
                    class="event-page-description event-page-editable"
                    placeholder="Add event description..."
                    escapeReverts
                    onInput={(text) =>
                      editSession.updateDraft("description", text)
                    }
                    onCommit={(text) =>
                      editSession.updateDraft("description", text.trim())
                    }
                  />
                </Show>

                {/* Pricing */}
                <Show
                  when={editSession.isEditing()}
                  fallback={
                    <Show when={pricingLabel()}>
                      <span class="event-page-pricing">{pricingLabel()}</span>
                    </Show>
                  }
                >
                  <PricingEditor
                    pricing={() => {
                      const draft = editSession.draft().pricing as PricingPayload | undefined;
                      return draft ?? (detail()?.event.pricing as PricingPayload) ?? {};
                    }}
                    onUpdate={(p) =>
                      editSession.updateDraft(
                        "pricing",
                        p as Record<string, unknown>,
                      )
                    }
                  />
                </Show>

                {/* Ticketing URL — underline input on its own line in edit mode */}
                <Show when={editSession.isEditing()}>
                  <input
                    type="url"
                    class="event-page-ticketing-underline"
                    placeholder="Ticketing URL (e.g. eventbrite.com)"
                    value={
                      editSession.draft().ticketing_url ??
                      detail()?.poster.ticketing_url ??
                      ""
                    }
                    onInput={(e) =>
                      editSession.updateDraft(
                        "ticketing_url",
                        e.currentTarget.value,
                      )
                    }
                  />
                </Show>

                <div class="event-page-actions">
                  {/* Ticketing URL — pill button in view mode */}
                  <Show when={!editSession.isEditing() && ticketingUrl()}>
                    <a
                      class="event-page-btn-primary"
                      href={ticketingUrl()!}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      <svg
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        stroke-width="1.5"
                        stroke-linecap="round"
                        stroke-linejoin="round"
                      >
                        <path d="M16.5 6v.75m0 3v.75m0 3v.75m0 3V18m-9-5.25h5.25M7.5 15h3M3.375 5.25c-.621 0-1.125.504-1.125 1.125v3.026a2.999 2.999 0 010 5.198v3.026c0 .621.504 1.125 1.125 1.125h17.25c.621 0 1.125-.504 1.125-1.125v-3.026a2.999 2.999 0 010-5.198V6.375c0-.621-.504-1.125-1.125-1.125H3.375z" />
                      </svg>
                      Score Tickets
                    </a>
                  </Show>
                  <Show when={!editSession.isEditing()}>
                    <Show when={detail()}>
                      <LikeButton
                        posterId={detail()!.poster.poster_id}
                        class="event-page-btn-secondary"
                      />
                    </Show>
                    <button
                      type="button"
                      class="event-page-btn-secondary"
                      onClick={handleShare}
                    >
                      <ShareIcon />
                      <span>Share</span>
                    </button>
                    <Show when={canEdit()}>
                      <button
                        type="button"
                        class="event-page-btn-secondary"
                        onClick={() => editSession.enterEditMode()}
                      >
                        <svg
                          viewBox="0 0 24 24"
                          fill="none"
                          stroke="currentColor"
                          stroke-width="1.5"
                          stroke-linecap="round"
                          stroke-linejoin="round"
                        >
                          <path d="m16.862 4.487 1.687-1.688a1.875 1.875 0 112.652 2.652L10.582 16.07a4.5 4.5 0 01-1.897 1.13L6 18l.8-2.685a4.5 4.5 0 011.13-1.897l8.932-8.931z" />
                          <path d="M19.5 7.125 16.862 4.487" />
                        </svg>
                        <span>Edit</span>
                      </button>
                    </Show>
                  </Show>
                  <Show when={editSession.isEditing()}>
                    <EditActionBar
                      primaryLabel="Save"
                      pendingLabel="Saving..."
                      pending={editSession.status() === "saving"}
                      disabled={!editSession.dirty()}
                      onPrimary={() => void editSession.save()}
                      onCancel={() => {
                        resetEditState();
                        editSession.exitEditMode();
                      }}
                      errorMessage={editSession.errorMessage()}
                    />
                  </Show>
                </div>
              </Show>
            </div>
          </div>
        </div>
      </Show>

      {/* Content (main + sidebar) */}
      <Show when={detail()}>
        <div class="event-page-bound event-page-content-inner">
          <div class="event-page-main">
            {/* About — paragraphs 2+ from header, plus Spotify/SoundCloud embeds */}
            <Show
              when={
                aboutExtraParagraphs().length > 0 ||
                displayEmbedUrls().length > 0 ||
                editSession.isEditing()
              }
            >
              <div class="event-page-section">
                <span class="event-page-section-label">About this event</span>
                <Show
                  when={editSession.isEditing()}
                  fallback={
                    <div
                      class="event-page-section-body event-page-about-prose"
                    >
                      <For each={aboutExtraParagraphs()}>
                        {(para) => <p innerHTML={renderInlineMarkdown(para)} />}
                      </For>
                      <For each={displayEmbedUrls()}>
                        {(url) => <EmbedIframe url={url} />}
                      </For>
                    </div>
                  }
                >
                  <div class="event-page-section-body event-page-about-prose">
                    {(() => {
                      let aboutInitial = "";
                      const parseParagraphs = (text: string) =>
                        text
                          .trim()
                          .split(/\n\s*\n/)
                          .map((p) => p.trim())
                          .filter(Boolean);
                      return (
                        <ContentEditableField
                          ref={(el) => {
                            aboutInitial = aboutExtraParagraphs().join("\n\n");
                            el.innerText = aboutInitial;
                          }}
                          class="event-page-about-editor event-page-editable"
                          placeholder="Add more details about this event..."
                          onInput={(text) => {
                            editSession.updateDraft(
                              "description_paragraphs",
                              parseParagraphs(text),
                            );
                          }}
                          onCommit={(text) => {
                            // Only write to draft if content actually changed —
                            // prevents accidental focus/blur on an empty editor
                            // from writing description_paragraphs: [] to the patch.
                            if (text.trim() !== aboutInitial) {
                              editSession.updateDraft(
                                "description_paragraphs",
                                parseParagraphs(text),
                              );
                            }
                          }}
                        />
                      );
                    })()}
                    <For each={displayEmbedUrls()}>
                      {(url, i) => (
                        <EditableEmbed
                          url={url}
                          index={i()}
                          onDelete={embedDraft.handleEmbedDelete}
                          onChange={embedDraft.handleEmbedChange}
                        />
                      )}
                    </For>
                  </div>
                </Show>
              </div>
            </Show>

            {/* Program */}
            <Show when={detail()?.event.lineup_text || (detail()?.event.performers?.length ?? 0) > 0 || editSession.isEditing()}>
              <div class="event-page-section">
                <span class="event-page-section-label">Program</span>
                <Show
                  when={editSession.isEditing()}
                  fallback={
                    <div class="event-page-section-body">
                      <p
                        innerHTML={renderInlineMarkdown(
                          detail()?.event.lineup_text ??
                            `Featuring ${(detail()?.event.performers ?? []).join(", ")}${venueName() ? ` at ${venueName()}.` : "."}`,
                        )}
                      />
                    </div>
                  }
                >
                  <div class="event-page-section-body event-page-about-prose">
                    {(() => {
                      let lineupInitial = "";
                      return (
                        <ContentEditableField
                          ref={(el) => {
                            lineupInitial = detail()?.event.lineup_text ?? "";
                            el.innerText = lineupInitial;
                          }}
                          class="event-page-about-editor event-page-editable"
                          placeholder="Add performers and lineup details..."
                          onCommit={(text) => {
                            // Only write to draft if content actually changed — writing ""
                            // for an untouched field would overwrite null and break the
                            // display-mode ?? fallback ("Featuring performers at venue").
                            if (text.trim() !== lineupInitial) {
                              editSession.updateDraft("lineup_text", text.trim());
                            }
                          }}
                        />
                      );
                    })()}
                  </div>
                </Show>
              </div>
            </Show>

            {/* People & Places */}
            <Show when={localEntities().length > 0 || editSession.isEditing()}>
              <div class="event-page-section">
                <div class="event-page-section-header-row">
                  <span class="event-page-section-label">People & Places</span>
                  <Show when={editSession.isEditing()}>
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
                  </Show>
                </div>
                <div class="event-page-entities">
                  <For each={localEntities()}>
                    {(entity, idx) => (
                      <EntityRow
                        entity={entity}
                        onClick={() => setEntitySheetIndex(idx())}
                        onRemove={
                          editSession.isEditing()
                            ? async () => {
                                const pid = detail()?.poster.poster_id;
                                const token = getAccessToken();
                                const eid = entity.entity_id;
                                if (!pid || !token || !eid) return;
                                try {
                                  await removeEntity(pid, eid, token);
                                  await refetchDetail();
                                } catch (e: any) {
                                  showError(e?.message ?? "Failed to remove entity");
                                }
                              }
                            : undefined
                        }
                      />
                    )}
                  </For>
                </div>
              </div>
            </Show>

            {/* Entity create overlay */}
            <Show when={creatingEntity()}>
              <EntitySheet
                mode="create"
                onSave={async (entity) => {
                  const pid = detail()?.poster.poster_id;
                  const token = getAccessToken();
                  if (!pid || !token) return;
                  try {
                    await addEntity(pid, entity, token);
                    setCreatingEntity(false);
                    await refetchDetail();
                  } catch (e: any) {
                    showError(e?.message ?? "Failed to add entity");
                  }
                }}
                onClose={() => setCreatingEntity(false)}
              />
            </Show>

            {/* Entity view / edit overlay */}
            <Show when={entitySheetIndex() != null}>
              {(() => {
                const idx = entitySheetIndex()!;
                const entity = localEntities()[idx];
                if (!entity) return null;
                return (
                  <EntitySheet
                    mode={editSession.isEditing() ? "edit" : "view"}
                    entity={entity}
                    onSave={async (updated) => {
                      const pid = detail()?.poster.poster_id;
                      const token = getAccessToken();
                      const eid = entity.entity_id;
                      if (!pid || !token || !eid) return;
                      try {
                        await patchEntity(pid, eid, updated, token);
                        setEntitySheetIndex(null);
                        await refetchDetail();
                      } catch (e: any) {
                        showError(e?.message ?? "Failed to update entity");
                      }
                    }}
                    onRemove={async () => {
                      const pid = detail()?.poster.poster_id;
                      const token = getAccessToken();
                      const eid = entity.entity_id;
                      if (!pid || !token || !eid) return;
                      try {
                        await removeEntity(pid, eid, token);
                        setEntitySheetIndex(null);
                        await refetchDetail();
                      } catch (e: any) {
                        showError(e?.message ?? "Failed to remove entity");
                      }
                    }}
                    onClose={() => setEntitySheetIndex(null)}
                  />
                );
              })()}
            </Show>

          </div>

          <EventPageSidebar
            events={similarEvents()}
            matchedByType={similarMatchedByType()}
            venueCity={venueCity()}
            currentEventType={currentEventType()}
            onNavigate={navigate}
          />
        </div>
      </Show>

      {/* Error or not found — clean centered state */}
      <Show when={!detail() && !detail.loading}>
        <EventPageEmpty
          errorMessage={fetchError()}
          onRetry={() => refetchDetail()}
          onBack={handleBack}
        />
      </Show>

      {/* Modals */}
      <Show when={eventSummary()}>
        <CalendarModal
          open={showCalendarModal()}
          onOpenChange={setShowCalendarModal}
          event={eventSummary()!}
          detail={detail()}
        />
      </Show>
      <CropDialog
        open={crop.showCropDialog()}
        onOpenChange={crop.setShowCropDialog}
        imageUrl={crop.pendingCropUrl()}
        onCropApplied={crop.handleCropApplied}
      />

      <Footer />

      <MediaLightbox
        src={lightbox.lightboxSrc() ?? null}
        alt={title()}
        closing={lightbox.lightboxClosing()}
        onClose={lightbox.closeLightbox}
      />

      <Show when={isEventPreviewMode(params) && params.posterId}>
        <EventPagePreviewBar
          posterId={params.posterId!}
          onBack={handleBack}
          onPublishComplete={() => navigate('/publish')}
        />
      </Show>
    </div>
  );
}

export default EventPage;
