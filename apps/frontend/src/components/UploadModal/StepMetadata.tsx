import { createSignal, createMemo, createEffect, onCleanup, For, Show } from 'solid-js';
import type { StepProps } from './types';
import { Button, Input } from '@/components/ui';
import AutocompleteInput, { type AutocompleteSuggestion } from '@/components/ui/AutocompleteInput';
import StepNavigation from './StepNavigation';
import { updateDraft, createDraft, uploadDraftImage } from '@lib/api/drafts';
import { showError } from '@stores/toast';
import { fetchVenueSuggestions, type VenueSuggestion } from '@/lib/api';

interface StepMetadataProps extends StepProps {
  draftId: string | null;
  onDraftSaved: () => void;
  onChangeImage?: () => void;
}

const URL_PATTERN = /^https?:\/\/[^\s/$.?#].[^\s]*$/i;
const AUTOSAVE_DELAY_MS = 1500;

function StepMetadata(props: StepMetadataProps) {
  const [urlInput, setUrlInput] = createSignal('');
  const [urlTouched, setUrlTouched] = createSignal(false);
  const [saving, setSaving] = createSignal(false);
  const [lastSaved, setLastSaved] = createSignal<Date | null>(null);
  const [dirty, setDirty] = createSignal(false);

  let saveTimeout: ReturnType<typeof setTimeout> | undefined;

  const isValidUrl = (url: string): boolean => {
    if (!url) return true;
    return URL_PATTERN.test(url);
  };

  const urlInputError = createMemo(() => {
    const url = urlInput().trim();
    if (!url || !urlTouched()) return null;
    if (!url.startsWith('http://') && !url.startsWith('https://')) {
      return 'URL must start with http:// or https://';
    }
    if (!isValidUrl(url)) {
      return 'Please enter a valid URL';
    }
    if (props.state.urls.includes(url)) {
      return 'This URL has already been added';
    }
    return null;
  });

  const ticketUrlError = createMemo(() => {
    const url = props.state.ticketUrl.trim();
    if (!url) return null;
    if (!url.startsWith('http://') && !url.startsWith('https://')) {
      return 'URL must start with http:// or https://';
    }
    if (!isValidUrl(url)) {
      return 'Please enter a valid URL';
    }
    return null;
  });

  const saveDraft = async () => {
    if (saving()) return;

    setSaving(true);

    try {
      const draftData = {
        urls: props.state.urls,
        ticket_url: props.state.ticketUrl || null,
        location_hint: props.state.locationHint || null,
        extra_context: props.state.extraContext || null,
        image_storage_path: props.state.imageStoragePath,
      };

      if (props.draftId) {
        await updateDraft(props.draftId, draftData);
      } else {
        let imagePath = props.state.imageStoragePath;

        if (!imagePath && props.state.file) {
          const imageBlob = props.state.croppedBlob || props.state.file;
          imagePath = await uploadDraftImage(imageBlob, props.state.file.name);
          props.onUpdate({ imageStoragePath: imagePath });
        }

        const draft = await createDraft({
          ...draftData,
          image_storage_path: imagePath,
        });
        props.onUpdate({ draftId: draft.id });
      }

      setLastSaved(new Date());
      setDirty(false);
      props.onDraftSaved();
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to save draft';
      showError(message);
    } finally {
      setSaving(false);
    }
  };

  const canSave = createMemo(() => {
    if (saving()) return false;
    if (!props.draftId) return true;
    return dirty();
  });

  const markDirty = () => {
    if (!dirty()) {
      setDirty(true);
    }
  };

  const scheduleSave = () => {
    if (saveTimeout) {
      clearTimeout(saveTimeout);
    }
    saveTimeout = setTimeout(() => {
      saveDraft();
    }, AUTOSAVE_DELAY_MS);
  };

  createEffect(() => {
    props.state.urls;
    props.state.ticketUrl;
    props.state.locationHint;
    props.state.extraContext;

    if (props.state.file) {
      scheduleSave();
    }
  });

  onCleanup(() => {
    if (saveTimeout) {
      clearTimeout(saveTimeout);
    }
  });

  const addUrl = () => {
    const url = urlInput().trim();
    if (url && isValidUrl(url) && !props.state.urls.includes(url)) {
      markDirty();
      props.onUpdate({ urls: [...props.state.urls, url] });
      setUrlInput('');
      setUrlTouched(false);
    }
  };

  const removeUrl = (index: number) => {
    markDirty();
    props.onUpdate({ urls: props.state.urls.filter((_, i) => i !== index) });
  };

  const handleUrlInputKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      addUrl();
    }
  };

  const buildAutocompleteSuggestion = (
    suggestion: VenueSuggestion,
  ): AutocompleteSuggestion => {
    const name = suggestion.name?.trim() ?? '';
    const address = suggestion.address?.trim() ?? '';
    const title = name || address || suggestion.label;
    const subtitle = name && address ? address : undefined;
    const value = address || title;

    return {
      value,
      title,
      subtitle,
    };
  };

  const fetchVenueAutocomplete = async (
    query: string,
  ): Promise<AutocompleteSuggestion[]> => {
    try {
      const results = await fetchVenueSuggestions(query);
      return results.map(buildAutocompleteSuggestion);
    } catch {
      // Autocomplete is optional; allow manual entry if lookup fails.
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
    <div class="p-6">
      <div class="flex items-center justify-between mb-6">
        <p class="font-mono text-sm text-fg-secondary">
          Add details to help us extract event information. All fields are optional.
        </p>
        <div class="flex items-center gap-2">
          <Show when={saving()}>
            <span class="font-mono text-xs text-fg-tertiary animate-pulse">Saving...</span>
          </Show>
          <Show when={!saving() && dirty()}>
            <span class="font-mono text-xs text-accent-gold">Unsaved changes</span>
          </Show>
          <Show when={!saving() && lastSaved()}>
            <span class="font-mono text-xs text-fg-tertiary">
              Saved at {formatLastSaved()}
            </span>
          </Show>
          <Button
            variant="secondary"
            size="sm"
            onClick={saveDraft}
            disabled={!canSave()}
          >
            Save Draft
          </Button>
        </div>
      </div>

      <Show when={props.state.previewUrl}>
        <div class="mb-6 flex items-start gap-4">
          <div class="w-20 h-28 bg-bg-secondary border border-border flex-shrink-0 overflow-hidden">
            <img
              src={props.state.previewUrl!}
              alt="Preview"
              class="w-full h-full object-cover"
            />
          </div>
          <div class="flex-1">
            <p class="font-mono text-sm text-fg-primary truncate mb-2">
              {props.state.file?.name ?? 'poster.jpg'}
            </p>
            <Show when={props.onChangeImage}>
              <Button variant="ghost" size="sm" onClick={props.onChangeImage}>
                <svg class="size-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
                </svg>
                Change Image
              </Button>
            </Show>
          </div>
        </div>
      </Show>

      <div class="space-y-4">
        <div>
          <label class="block font-mono text-sm font-medium text-fg-primary mb-1">
            Event URLs
          </label>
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
              class="flex-1"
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
                      <path fill-rule="evenodd" d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z" clip-rule="evenodd" />
                    </svg>
                  </button>
                </div>
              )}
            </For>
          </div>
        </div>

        <div>
          <Input
            id="ticket-url"
            type="url"
            label="Ticket URL"
            value={props.state.ticketUrl}
            onInput={(e) => {
              markDirty();
              props.onUpdate({ ticketUrl: (e.target as HTMLInputElement).value });
            }}
            placeholder="https://eventbrite.com/..."
            hint={ticketUrlError() ? undefined : "Eventbrite, Ticketmaster, or direct ticket purchase link"}
            error={ticketUrlError() ?? undefined}
          />
          <Show when={ticketUrlError()}>
            <p class="mt-1 font-mono text-xs text-accent-red">{ticketUrlError()}</p>
          </Show>
        </div>

        <AutocompleteInput
          id="venue-address"
          label="Venue Address"
          value={props.state.locationHint}
          onValueChange={(value) => {
            markDirty();
            props.onUpdate({ locationHint: value });
          }}
          fetchSuggestions={fetchVenueAutocomplete}
          placeholder="Start typing an address..."
          hint="Autocomplete from venue data (or type manually if unsure)"
        />

        <div>
          <label class="block font-mono text-sm font-medium text-fg-primary mb-1" for="extra-context">
            Additional Context
          </label>
          <textarea
            id="extra-context"
            value={props.state.extraContext}
            onInput={(e) => {
              markDirty();
              props.onUpdate({ extraContext: (e.target as HTMLTextAreaElement).value });
            }}
            placeholder="Any extra info about the event..."
            class="w-full px-3 py-2 bg-bg-secondary border border-border rounded font-mono text-sm text-fg-primary placeholder:text-fg-tertiary focus:border-accent-blue-green focus:outline-none resize-none"
            rows={3}
          />
          <p class="mt-1 font-mono text-xs text-fg-tertiary flex justify-between">
            <span>Artist names, genres, special notes, etc. (max 5000 chars)</span>
            <span class={props.state.extraContext.length > 5000 ? 'text-accent-red' : ''}>
              {props.state.extraContext.length}/5000
            </span>
          </p>
        </div>
      </div>

      <StepNavigation
        onBack={props.onBack}
        onNext={props.onNext}
        nextLabel="Upload"
        nextDisabled={!canProceed()}
      />
    </div>
  );
}

export default StepMetadata;
