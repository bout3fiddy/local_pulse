import { createSignal, createMemo, createUniqueId, For, Show } from 'solid-js';
import { AutocompleteInput, Button, Input, type AutocompleteSuggestion } from '@/components/ui';
import { fetchVenueSuggestions, type VenueSuggestion } from '@/lib/api';
import { validateUrlFormat } from '@/utils/url';

interface EventDetailsFormProps {
  locationHint: string;
  extraContext: string;
  urls: string[];
  ticketUrl: string;
  onLocationChange: (value: string, placeId: string | null) => void;
  onExtraContextChange: (value: string) => void;
  onAddUrl: (url: string) => void;
  onRemoveUrl: (index: number) => void;
  onTicketUrlChange: (value: string) => void;
}

const MAX_CONTEXT_CHARS = 20_000;

function EventDetailsForm(props: EventDetailsFormProps) {
  const [urlInput, setUrlInput] = createSignal('');
  const [urlTouched, setUrlTouched] = createSignal(false);
  const contextId = createUniqueId();
  const ticketId = createUniqueId();

  const urlInputError = createMemo(() => {
    if (!urlTouched()) return null;
    const url = urlInput();
    const formatError = validateUrlFormat(url);
    if (formatError) return formatError;
    if (props.urls.includes(url.trim())) return 'This URL has already been added';
    return null;
  });

  const ticketUrlError = createMemo(() => validateUrlFormat(props.ticketUrl));

  const addUrl = () => {
    const url = urlInput().trim();
    if (url && !urlInputError()) {
      props.onAddUrl(url);
      setUrlInput('');
      setUrlTouched(false);
    }
  };

  const handleUrlKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      addUrl();
    }
  };

  const buildSuggestion = (s: VenueSuggestion): AutocompleteSuggestion => {
    const name = s.name?.trim() ?? '';
    const address = s.address?.trim() ?? '';
    const title = name || address || s.label;
    const subtitle = name && address ? address : undefined;
    return {
      value: address || title,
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

  return (
    <div class="flex flex-col gap-6">
      <div class="flex flex-col gap-1">
        <label class="font-mono text-sm font-medium text-[#1F1814] tracking-[0.05em]">
          Venue address <span class="text-[var(--color-accent-red)]">*</span>
        </label>
        <AutocompleteInput
          value={props.locationHint}
          onValueChange={(value) => props.onLocationChange(value, null)}
          onSelectSuggestion={(s) => props.onLocationChange(s.value, s.placeId ?? null)}
          fetchSuggestions={fetchSuggestions}
          placeholder="Start typing an address..."
          hint="Autocomplete from venue data, or type manually"
        />
      </div>

      <div class="flex flex-col gap-1">
        <label for={contextId} class="font-mono text-sm font-medium text-[#1F1814] tracking-[0.05em]">
          Additional context
        </label>
        <textarea
          id={contextId}
          value={props.extraContext}
          onInput={(e) => props.onExtraContextChange((e.target as HTMLTextAreaElement).value)}
          placeholder="Artist names, genres, special notes..."
          class="w-full rounded-lg border border-[#1F18141F] bg-white px-4 py-[14px] font-sans text-[15px] leading-[20px] text-[#1F1814] placeholder:text-[#B8ADA3] focus:border-[var(--color-accent-cyan)] focus:outline-none resize-none"
          rows={3}
        />
        <div class="flex justify-between">
          <span class="text-[11px] leading-[16px] font-mono text-[#B8ADA3]">
            Any extra info that helps identify the event
          </span>
          <span
            class="text-[11px] leading-[16px] font-mono"
            classList={{
              'text-[var(--color-accent-red)]': props.extraContext.length > MAX_CONTEXT_CHARS,
              'text-[#B8ADA3]': props.extraContext.length <= MAX_CONTEXT_CHARS,
            }}
          >
            {props.extraContext.length.toLocaleString()}/{MAX_CONTEXT_CHARS.toLocaleString()}
          </span>
        </div>
      </div>

      <div class="flex flex-col gap-1">
        <label class="font-mono text-sm font-medium text-[#1F1814] tracking-[0.05em]">
          URLs
        </label>
        <div class="flex gap-2">
          <Input
            type="url"
            value={urlInput()}
            onInput={(e) => {
              setUrlInput((e.target as HTMLInputElement).value);
              if (!urlTouched()) setUrlTouched(true);
            }}
            onBlur={() => setUrlTouched(true)}
            onKeyDown={handleUrlKeyDown}
            placeholder="https://facebook.com/events/..."
            error={urlInputError() ?? undefined}
          />
          <Button
            variant="secondary"
            size="sm"
            disabled={!urlInput().trim() || !!urlInputError()}
            onClick={addUrl}
          >
            Add
          </Button>
        </div>

        <Show when={props.urls.length > 0}>
          <div class="flex flex-wrap gap-2 mt-1">
            <For each={props.urls}>
              {(url, index) => (
                <span class="inline-flex items-center gap-[6px] rounded-md bg-[#1F18140A] px-3 py-[6px] font-mono text-[11px] leading-[16px] text-[#5A524A]">
                  {url.replace(/^https?:\/\//, '').replace(/\/$/, '')}
                  <button
                    type="button"
                    class="text-[#857A70] hover:text-[var(--color-accent-red)] transition-colors"
                    onClick={() => props.onRemoveUrl(index())}
                    aria-label={`Remove ${url}`}
                  >
                    ×
                  </button>
                </span>
              )}
            </For>
          </div>
        </Show>
        <span class="text-[11px] leading-[16px] font-mono text-[#B8ADA3]">
          Facebook events, venue websites, or pages with event details
        </span>
      </div>

      <div class="flex flex-col gap-1">
        <label for={ticketId} class="font-mono text-sm font-medium text-[#1F1814] tracking-[0.05em]">
          Ticket URL
        </label>
        <Input
          id={ticketId}
          type="url"
          value={props.ticketUrl}
          onInput={(e) => props.onTicketUrlChange((e.target as HTMLInputElement).value)}
          placeholder="https://eventbrite.com/..."
          error={ticketUrlError() ?? undefined}
        />
        <span class="text-[11px] leading-[16px] font-mono text-[#B8ADA3]">
          Eventbrite, Ticketmaster, or direct purchase link
        </span>
      </div>
    </div>
  );
}

export default EventDetailsForm;
