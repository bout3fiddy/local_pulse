import { createSignal, createMemo, createEffect, onCleanup, For, Show, on } from 'solid-js';
import type { StepProps, UploadMediaItem, UploadState } from './types';
import { AutocompleteInput, Button, Input, type AutocompleteSuggestion } from '@/components/ui';
import { updateDraft, createDraft } from '@/lib/api/drafts';
import { handleAuthError } from '@/lib/api/authErrors';
import { showErrorWithFallback } from '@/lib/toast/showErrorWithFallback';
import { showError } from '@/stores/toast';
import { fetchVenueSuggestions, type VenueSuggestion } from '@/lib/api';
import { buildDraftPayload } from './draftHelpers';

interface StepMetadataProps extends StepProps {
  draftId: string | null;
  onDraftSaved: () => void;
  onChangeImage?: () => void;
  onEditImage?: () => void;
  onProcess?: () => void;
  onRetry?: () => void;
  onPersistMedia: (draftId: string) => Promise<void>;
}

const URL_PATTERN = /^https?:\/\/[^\s/$.?#].[^\s]*$/i;
const AUTOSAVE_DELAY_MS = 1500;

const buildMediaSignature = (item: UploadMediaItem) => ({
  id: item.id,
  draftMediaId: item.draftMediaId,
  storagePath: item.storagePath,
  mediaType: item.mediaType,
  sortOrder: item.sortOrder,
  isPrimary: item.isPrimary,
  fileKey: item.file ? `${item.file.name}:${item.file.size}:${item.file.lastModified}` : null,
});

const buildDraftSignature = (state: UploadState) =>
  JSON.stringify({
    urls: state.urls,
    ticketUrl: state.ticketUrl.trim(),
    locationHint: state.locationHint.trim(),
    extraContext: state.extraContext.trim(),
    imageStoragePath: state.imageStoragePath,
    media: state.media.map(buildMediaSignature),
  });

const hasDraftContent = (state: UploadState) =>
  state.media.length > 0 ||
  state.urls.length > 0 ||
  state.ticketUrl.trim().length > 0 ||
  state.locationHint.trim().length > 0 ||
  state.extraContext.trim().length > 0;

function StepMetadata(props: StepMetadataProps) {
  const [urlInput, setUrlInput] = createSignal('');
  const [urlTouched, setUrlTouched] = createSignal(false);
  const [saving, setSaving] = createSignal(false);
  const [authBlocked, setAuthBlocked] = createSignal(false);
  const [lastSaved, setLastSaved] = createSignal<Date | null>(null);
  const [lastSavedSignature, setLastSavedSignature] = createSignal<string | null>(null);
  const draftStatus = () => props.state.draftStatus;
  const draftError = () => props.state.draftError;
  const currentSignature = createMemo(() => buildDraftSignature(props.state));
  const hasContent = createMemo(() => hasDraftContent(props.state));
  const hasDraftChanges = createMemo(() => {
    const lastSignature = lastSavedSignature();
    if (!lastSignature) {
      return hasContent();
    }
    return currentSignature() !== lastSignature;
  });

  let previousDraftId: string | null = null;
  let saveTimeout: ReturnType<typeof setTimeout> | undefined;

  const getUrlError = (url: string, existingUrls?: string[]): string | null => {
    const trimmed = url.trim();
    if (!trimmed) return null;
    if (!trimmed.startsWith('http://') && !trimmed.startsWith('https://')) {
      return 'URL must start with http:// or https://';
    }
    if (!URL_PATTERN.test(trimmed)) {
      return 'Please enter a valid URL';
    }
    if (existingUrls?.includes(trimmed)) {
      return 'This URL has already been added';
    }
    return null;
  };

  const urlInputError = createMemo(() => {
    if (!urlTouched()) return null;
    return getUrlError(urlInput(), props.state.urls);
  });

  const ticketUrlError = createMemo(() => {
    return getUrlError(props.state.ticketUrl);
  });

  const saveDraft = async (options: { refetch?: boolean } = {}) => {
    if (authBlocked() || saving() || !hasDraftChanges()) return;
    const isNewDraft = !props.draftId;

    setSaving(true);

    try {
      let draftId = props.draftId;
      if (!draftId) {
        const draftData = buildDraftPayload(props.state, props.state.imageStoragePath);
        const draft = await createDraft(draftData);
        draftId = draft.id;
        props.onUpdate({ draftId: draft.id });
      }

      await props.onPersistMedia(draftId);
      const draftData = buildDraftPayload(props.state, props.state.imageStoragePath);
      await updateDraft(draftId, draftData);

      setLastSaved(new Date());
      setLastSavedSignature(currentSignature());
      if (options.refetch !== false || isNewDraft) {
        props.onDraftSaved();
      }
    } catch (err) {
      if (handleAuthError(err)) {
        setAuthBlocked(true);
        return;
      }
      showErrorWithFallback(err, 'Failed to save draft', showError);
    } finally {
      setSaving(false);
    }
  };

  const canSave = createMemo(() => {
    if (saving() || authBlocked()) return false;
    return hasDraftChanges();
  });

  const scheduleSave = () => {
    if (saveTimeout) {
      clearTimeout(saveTimeout);
    }
    saveTimeout = setTimeout(() => {
      void saveDraft({ refetch: false });
    }, AUTOSAVE_DELAY_MS);
  };

  createEffect(() => {
    if (authBlocked() || saving() || !hasDraftChanges() || !hasContent()) return;
    scheduleSave();
  });

  createEffect(
    on(
      () => props.draftId,
      (draftId) => {
        if (draftId === previousDraftId) return;

        if (!draftId) {
          setLastSaved(null);
          setLastSavedSignature(null);
          previousDraftId = draftId;
          return;
        }

        if (previousDraftId && previousDraftId !== draftId) {
          setLastSaved(null);
        }

        setLastSavedSignature(currentSignature());
        previousDraftId = draftId;
      }
    )
  );

  onCleanup(() => {
    if (saveTimeout) {
      clearTimeout(saveTimeout);
    }
  });

  const addUrl = () => {
    const url = urlInput().trim();
    if (url && !getUrlError(url, props.state.urls)) {
      props.onUpdate({ urls: [...props.state.urls, url] });
      setUrlInput('');
      setUrlTouched(false);
    }
  };

  const removeUrl = (index: number) => {
    props.onUpdate({ urls: props.state.urls.filter((_, i) => i !== index) });
  };

  const handleUrlInputKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      addUrl();
    }
  };

  const buildAutocompleteSuggestion = (suggestion: VenueSuggestion): AutocompleteSuggestion => {
    const name = suggestion.name?.trim() ?? '';
    const address = suggestion.address?.trim() ?? '';
    const title = name || address || suggestion.label;
    const subtitle = name && address ? address : undefined;
    const value = address || title;

    return {
      value,
      title,
      subtitle,
      placeId: suggestion.place_id ?? undefined,
      mapsUrl: suggestion.google_maps_uri ?? undefined,
    };
  };

  const fetchVenueAutocomplete = async (query: string): Promise<AutocompleteSuggestion[]> => {
    try {
      const results = await fetchVenueSuggestions(query);
      return results.map(buildAutocompleteSuggestion);
    } catch {
      return [];
    }
  };

  const canProceed = () => {
    return !ticketUrlError() && !urlInputError();
  };

  const formatLastSaved = (): string => {
    const saved = lastSaved();
    if (!saved) return '';
    return saved.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });
  };

  return (
    <div class="px-6 pt-6 flex flex-col h-full">
      <Show when={draftStatus() === 'failed'}>
        <div class="mb-4 rounded border border-accent-red/40 bg-accent-red/10 px-3 py-2">
          <p class="font-mono text-sm text-accent-red font-semibold">Processing failed</p>
          <p class="font-mono text-xs text-fg-secondary">
            {draftError() || 'Fixing issues — your draft is saved.'}
          </p>
          <Show when={props.onRetry}>
            <div class="mt-2">
              <Button size="sm" variant="secondary" onClick={props.onRetry}>
                Retry processing
              </Button>
            </div>
          </Show>
        </div>
      </Show>
      <Show when={draftStatus() === 'processing'}>
        <div class="mb-4 rounded border border-border bg-bg-tertiary px-3 py-2">
          <p class="font-mono text-xs text-fg-secondary">
            Processing in background. You can close this modal; we’ll notify when it’s ready.
          </p>
        </div>
      </Show>

      {/* Form Fields */}
      <div class="flex-1 overflow-y-auto space-y-6 pb-2">
        {/* Venue Address */}
        <div>
          <label
            class="block font-mono text-sm font-medium text-fg-primary mb-1"
            for="venue-address"
          >
            Venue Address <span class="text-accent-red">*</span>
          </label>
          <AutocompleteInput
            id="venue-address"
            value={props.state.locationHint}
            onValueChange={(value) => {
              props.onUpdate({ locationHint: value, venuePlaceId: null });
            }}
            onSelectSuggestion={(suggestion) => {
              props.onUpdate({ venuePlaceId: suggestion.placeId ?? null });
            }}
            fetchSuggestions={fetchVenueAutocomplete}
            placeholder="Start typing an address..."
            hint="Autocomplete from venue data (or type manually if unsure)"
            class="!py-2"
          />
        </div>

        {/* Additional Context */}
        <div>
          <label
            class="block font-mono text-sm font-medium text-fg-primary mb-1"
            for="extra-context"
          >
            Additional Context
          </label>
          <textarea
            id="extra-context"
            value={props.state.extraContext}
            onInput={(e) => {
              props.onUpdate({ extraContext: (e.target as HTMLTextAreaElement).value });
            }}
            placeholder="Artist names, genres, special notes..."
            class="w-full px-3 py-2 bg-bg-secondary border border-border rounded font-mono text-sm text-fg-primary placeholder:text-fg-tertiary focus:border-accent-cyan focus:outline-none resize-none"
            rows={5}
          />
          <p class="mt-1 font-mono text-xs text-fg-tertiary flex justify-between">
            <span>Any extra info that helps identify the event</span>
            <span class={props.state.extraContext.length > 20000 ? 'text-accent-red' : ''}>
              {props.state.extraContext.length}/20000
            </span>
          </p>
        </div>

        {/* URLs */}
        <div class="space-y-3">
          <div>
            <label class="block font-mono text-sm font-medium text-fg-primary mb-1">URLs</label>
            <p class="font-mono text-xs text-fg-tertiary mb-2">
              Facebook events, venue websites, or any pages with event details
            </p>
            <div class="flex gap-2">
              <Input
                id="url-input"
                type="url"
                value={urlInput()}
                onInput={(e) => {
                  setUrlInput((e.target as HTMLInputElement).value);
                  if (!urlTouched()) setUrlTouched(true);
                }}
                onBlur={() => setUrlTouched(true)}
                onKeyDown={handleUrlInputKeyDown}
                placeholder="https://facebook.com/events/..."
                class="flex-1 !py-1.5"
                error={urlInputError() ?? undefined}
              />
              <Button
                variant="secondary"
                onClick={addUrl}
                disabled={!urlInput().trim() || !!urlInputError()}
              >
                Add
              </Button>
            </div>
            <Show when={urlInputError()}>
              <p class="mt-1 font-mono text-xs text-accent-red">{urlInputError()}</p>
            </Show>
            <div class="mt-2 space-y-1">
              <For each={props.state.urls}>
                {(url, index) => (
                  <div class="flex items-center gap-2 px-2 py-1 bg-bg-secondary border border-border text-sm font-mono">
                    <span class="flex-1 truncate text-fg-secondary">{url}</span>
                    <button
                      type="button"
                      onClick={() => removeUrl(index())}
                      class="text-fg-tertiary hover:text-accent-red"
                    >
                      <svg class="size-4" viewBox="0 0 20 20" fill="currentColor">
                        <path
                          fill-rule="evenodd"
                          d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z"
                          clip-rule="evenodd"
                        />
                      </svg>
                    </button>
                  </div>
                )}
              </For>
            </div>
          </div>

          {/* Ticket URL */}
          <div>
            <label class="block font-mono text-xs text-fg-tertiary mb-1" for="ticket-url">
              Eventbrite, Ticketmaster, or direct ticket purchase link
            </label>
            <Input
              id="ticket-url"
              type="url"
              value={props.state.ticketUrl}
              onInput={(e) => {
                props.onUpdate({ ticketUrl: (e.target as HTMLInputElement).value });
              }}
              placeholder="https://eventbrite.com/..."
              class="!py-1.5"
              error={ticketUrlError() ?? undefined}
            />
            <Show when={ticketUrlError()}>
              <p class="mt-1 font-mono text-xs text-accent-red">{ticketUrlError()}</p>
            </Show>
          </div>
        </div>
      </div>

      {/* Footer with status and actions */}
      <div class="mt-4 py-4 flex items-center justify-between">
        {/* Left side: Cancel, Change Image, Save Draft */}
        <div class="flex items-center gap-3">
          <Button variant="ghost" size="sm" onClick={props.onClose}>
            Cancel
          </Button>
          <Show when={props.onEditImage}>
            <Button variant="ghost" size="sm" onClick={props.onEditImage}>
              Change Image
            </Button>
          </Show>
          <Show when={saving()}>
            <span class="font-mono text-xs text-fg-tertiary animate-pulse">Saving...</span>
          </Show>
          <Show when={!saving() && hasDraftChanges()}>
            <span class="font-mono text-xs text-accent-blue">Unsaved</span>
          </Show>
          <Show when={!saving() && !hasDraftChanges() && lastSaved()}>
            <span class="font-mono text-xs text-fg-tertiary">Saved {formatLastSaved()}</span>
          </Show>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => void saveDraft()}
            disabled={!canSave()}
            type="button"
          >
            Save Draft
          </Button>
        </div>

        {/* Right side: Process */}
        <Button
          variant="primary"
          size="sm"
          onClick={props.onProcess ?? props.onNext}
          disabled={!canProceed()}
          type="button"
        >
          Process
        </Button>
      </div>
    </div>
  );
}

export default StepMetadata;
