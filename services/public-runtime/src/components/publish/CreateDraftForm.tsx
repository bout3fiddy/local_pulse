import { createMemo, createUniqueId } from 'solid-js';
import { AutocompleteInput, Input, type AutocompleteSuggestion } from '@/components/ui';
import { fetchVenueSuggestions, type VenueSuggestion } from '@/lib/api';
import { validateUrlFormat } from '@/utils/url';
import {
  EVENT_TYPE_SUGGESTIONS,
  type EventDateRange,
  type EventDraftData,
  type EventEmbedUrl,
  type EventPricing,
} from '@/pages/publish/eventDraftTypes';
import DatetimeRangeList from './fields/DatetimeRangeList';
import EmbedUrlsInput from './fields/EmbedUrlsInput';
import PricingField from './fields/PricingField';
import StatusFlagsFieldset from './fields/StatusFlagsFieldset';
import TagInput from './fields/TagInput';

interface CreateDraftFormProps {
  data: EventDraftData;
  onUpdate: (patch: Partial<EventDraftData>) => void;
}

/**
 * Single long-form Create Draft form. Replaces the old `EventDetailsForm`
 * (which only collected location_hint + extra_context + a few URLs) with
 * the full EventDraftData shape: title, datetimes, venue, city, event_type,
 * tags, description, description_paragraphs, performers, lineup_text,
 * pricing, embed_urls, ticketing_url, status flags.
 *
 * The form is purely a controlled component — all state lives in the parent
 * (``CreateDraftPage``) and reaches us via ``data`` + ``onUpdate``.
 */
function CreateDraftForm(props: CreateDraftFormProps) {
  const titleId = createUniqueId();
  const cityId = createUniqueId();
  const descriptionId = createUniqueId();
  const descriptionParagraphsId = createUniqueId();
  const lineupId = createUniqueId();
  const ticketingId = createUniqueId();
  const eventTypeListId = createUniqueId();

  const ticketUrlError = createMemo(() => {
    if (!props.data.ticketing_url) return null;
    return validateUrlFormat(props.data.ticketing_url);
  });

  const buildSuggestion = (s: VenueSuggestion): AutocompleteSuggestion => {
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
  };

  const fetchSuggestions = async (query: string): Promise<AutocompleteSuggestion[]> => {
    try {
      const results = await fetchVenueSuggestions(query);
      return results.map(buildSuggestion);
    } catch {
      return [];
    }
  };

  const updateRanges = (ranges: EventDateRange[]) => {
    props.onUpdate({ event_datetime_ranges: ranges });
  };

  const updatePricing = (pricing: EventPricing | null) => {
    props.onUpdate({ pricing });
  };

  const updateEmbeds = (embeds: EventEmbedUrl[]) => {
    props.onUpdate({ embed_urls: embeds });
  };

  const addTag = (tag: string) => {
    props.onUpdate({ tags: [...props.data.tags, tag] });
  };
  const removeTag = (index: number) => {
    props.onUpdate({ tags: props.data.tags.filter((_, i) => i !== index) });
  };

  const addPerformer = (name: string) => {
    props.onUpdate({ performers: [...props.data.performers, name] });
  };
  const removePerformer = (index: number) => {
    props.onUpdate({ performers: props.data.performers.filter((_, i) => i !== index) });
  };

  return (
    <div class="flex flex-col gap-8">
      {/* Section 1: Core */}
      <section class="flex flex-col gap-5 rounded-lg border border-[#1F18141F] bg-white p-5">
        <h2 class="font-mono text-[12px] uppercase tracking-[0.08em] text-[var(--color-action-primary)]">
          Core
        </h2>

        <Input
          id={titleId}
          label="Title"
          required
          value={props.data.title}
          placeholder="Omar Souleyman"
          onInput={(e) => props.onUpdate({ title: (e.currentTarget as HTMLInputElement).value })}
        />

        <DatetimeRangeList ranges={props.data.event_datetime_ranges} onChange={updateRanges} />

        <div class="flex flex-col gap-1">
          <label class="font-mono text-sm font-medium text-[#1F1814] tracking-[0.05em]">
            Venue <span class="text-[var(--color-accent-red)]">*</span>
          </label>
          <AutocompleteInput
            value={props.data.venue_name}
            onValueChange={(value) => props.onUpdate({ venue_name: value })}
            onSelectSuggestion={(s) => {
              const suggestionTitle = (s.title ?? s.value).trim();
              const subtitle = s.subtitle?.trim() ?? '';
              const cityCandidate = subtitle.split(',').slice(-2, -1)[0]?.trim();
              props.onUpdate({
                venue_name: suggestionTitle || s.value,
                venue_city: cityCandidate || props.data.venue_city || null,
              });
            }}
            fetchSuggestions={fetchSuggestions}
            placeholder="Start typing a venue name…"
            hint="Pick from Google Places or type manually."
          />
        </div>

        <Input
          id={cityId}
          label="City"
          value={props.data.venue_city ?? ''}
          placeholder="Amsterdam"
          onInput={(e) => props.onUpdate({ venue_city: (e.currentTarget as HTMLInputElement).value || null })}
        />

        <div class="flex flex-col gap-1">
          <label
            for="event-type-input"
            class="font-mono text-sm font-medium text-[#1F1814] tracking-[0.05em]"
          >
            Event type
          </label>
          <input
            id="event-type-input"
            type="text"
            list={eventTypeListId}
            value={props.data.event_type ?? ''}
            placeholder="concert"
            onInput={(e) =>
              props.onUpdate({
                event_type:
                  (e.currentTarget as HTMLInputElement).value.trim() || null,
              })
            }
            class="w-full rounded-lg border border-[#1F18141F] bg-white px-4 py-3 font-sans text-[14px] text-[#1F1814] placeholder:text-[#B8ADA3] focus:border-[var(--color-accent-cyan)] focus:outline-none"
          />
          <datalist id={eventTypeListId}>
            {EVENT_TYPE_SUGGESTIONS.map((suggestion) => (
              <option value={suggestion} />
            ))}
          </datalist>
          <p class="font-mono text-[11px] leading-[16px] text-[#B8ADA3]">
            Free entry. Backend normalizes casing.
          </p>
        </div>
      </section>

      {/* Section 2: Content */}
      <section class="flex flex-col gap-5 rounded-lg border border-[#1F18141F] bg-white p-5">
        <h2 class="font-mono text-[12px] uppercase tracking-[0.08em] text-[var(--color-action-primary)]">
          Content
        </h2>

        <div class="flex flex-col gap-1">
          <label
            for={descriptionId}
            class="font-mono text-sm font-medium text-[#1F1814] tracking-[0.05em]"
          >
            Description
          </label>
          <textarea
            id={descriptionId}
            value={props.data.description ?? ''}
            placeholder="One short paragraph that hooks readers."
            class="w-full rounded-lg border border-[#1F18141F] bg-white px-4 py-3 font-sans text-[14px] leading-[20px] text-[#1F1814] placeholder:text-[#B8ADA3] focus:border-[var(--color-accent-cyan)] focus:outline-none resize-none"
            rows={3}
            onInput={(e) =>
              props.onUpdate({
                description: (e.currentTarget as HTMLTextAreaElement).value || null,
              })
            }
          />
        </div>

        <div class="flex flex-col gap-1">
          <label
            for={descriptionParagraphsId}
            class="font-mono text-sm font-medium text-[#1F1814] tracking-[0.05em]"
          >
            About this event (longer body)
          </label>
          <textarea
            id={descriptionParagraphsId}
            value={props.data.description_paragraphs.join('\n\n')}
            placeholder="Optional longer body. Separate paragraphs with a blank line."
            class="w-full rounded-lg border border-[#1F18141F] bg-white px-4 py-3 font-sans text-[14px] leading-[20px] text-[#1F1814] placeholder:text-[#B8ADA3] focus:border-[var(--color-accent-cyan)] focus:outline-none resize-none"
            rows={6}
            onInput={(e) => {
              const raw = (e.currentTarget as HTMLTextAreaElement).value;
              const paragraphs = raw
                .split(/\n\s*\n/)
                .map((p) => p.trim())
                .filter(Boolean);
              props.onUpdate({ description_paragraphs: paragraphs });
            }}
          />
        </div>

        <TagInput
          label="Tags"
          values={props.data.tags}
          onAdd={addTag}
          onRemove={removeTag}
          placeholder="dabke, techno, energetic…"
          hint="Free entry — backend normalizes (lowercase, slug, dedupe)."
        />

        <TagInput
          label="Performers"
          values={props.data.performers}
          onAdd={addPerformer}
          onRemove={removePerformer}
          placeholder="Add a performer…"
          hint="Used for the PROGRAM section if you don't override below."
        />

        <div class="flex flex-col gap-1">
          <label
            for={lineupId}
            class="font-mono text-sm font-medium text-[#1F1814] tracking-[0.05em]"
          >
            Lineup text (override)
          </label>
          <textarea
            id={lineupId}
            value={props.data.lineup_text ?? ''}
            placeholder="Featuring Omar Souleyman."
            class="w-full rounded-lg border border-[#1F18141F] bg-white px-4 py-3 font-sans text-[14px] leading-[20px] text-[#1F1814] placeholder:text-[#B8ADA3] focus:border-[var(--color-accent-cyan)] focus:outline-none resize-none"
            rows={2}
            onInput={(e) =>
              props.onUpdate({
                lineup_text: (e.currentTarget as HTMLTextAreaElement).value || null,
              })
            }
          />
          <p class="font-mono text-[11px] leading-[16px] text-[#B8ADA3]">
            Optional. Leave blank to auto-generate from performers.
          </p>
        </div>

        <EmbedUrlsInput embeds={props.data.embed_urls} onChange={updateEmbeds} />
      </section>

      {/* Section 3: Logistics */}
      <section class="flex flex-col gap-5 rounded-lg border border-[#1F18141F] bg-white p-5">
        <h2 class="font-mono text-[12px] uppercase tracking-[0.08em] text-[var(--color-action-primary)]">
          Logistics
        </h2>

        <PricingField pricing={props.data.pricing} onChange={updatePricing} />

        <Input
          id={ticketingId}
          label="Ticketing URL"
          type="url"
          value={props.data.ticketing_url ?? ''}
          placeholder="https://eventbrite.com/…"
          error={ticketUrlError() ?? undefined}
          onInput={(e) =>
            props.onUpdate({
              ticketing_url: (e.currentTarget as HTMLInputElement).value || null,
            })
          }
        />

        <StatusFlagsFieldset
          isCancelled={props.data.is_cancelled}
          isSoldOut={props.data.is_sold_out}
          isPostponed={props.data.is_postponed}
          onChange={props.onUpdate}
        />
      </section>
    </div>
  );
}

export default CreateDraftForm;
