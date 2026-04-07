import { createSignal, For, Show, createUniqueId } from 'solid-js';
import {
  detectEmbedPlatform,
  type EventEmbedUrl,
} from '@/pages/publish/eventDraftTypes';

interface EmbedUrlsInputProps {
  embeds: EventEmbedUrl[];
  onChange: (embeds: EventEmbedUrl[]) => void;
  max?: number;
}

const DEFAULT_MAX = 3;

function EmbedUrlsInput(props: EmbedUrlsInputProps) {
  const [draft, setDraft] = createSignal('');
  const [error, setError] = createSignal<string | null>(null);
  const inputId = createUniqueId();

  const max = () => props.max ?? DEFAULT_MAX;

  const addEmbed = () => {
    setError(null);
    const url = draft().trim();
    if (!url) return;
    const platform = detectEmbedPlatform(url);
    if (!platform) {
      setError('Only Spotify, SoundCloud, and YouTube URLs are supported.');
      return;
    }
    if (props.embeds.some((embed) => embed.url === url)) {
      setError('That URL is already added.');
      return;
    }
    if (props.embeds.length >= max()) {
      setError(`Up to ${max()} embeds.`);
      return;
    }
    props.onChange([...props.embeds, { url, platform }]);
    setDraft('');
  };

  const removeAt = (index: number) => {
    props.onChange(props.embeds.filter((_, i) => i !== index));
  };

  return (
    <div class="flex flex-col gap-2">
      <label for={inputId} class="font-mono text-sm font-medium text-[#1F1814] tracking-[0.05em]">
        Embeds
      </label>
      <div class="flex gap-2">
        <input
          id={inputId}
          type="url"
          class="flex-1 rounded-lg border border-[#1F18141F] bg-white px-3 py-2 font-sans text-[14px] text-[#1F1814] placeholder:text-[#B8ADA3] focus:border-[var(--color-accent-cyan)] focus:outline-none"
          placeholder="https://open.spotify.com/artist/..."
          value={draft()}
          onInput={(e) => setDraft((e.currentTarget as HTMLInputElement).value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault();
              addEmbed();
            }
          }}
        />
        <button
          type="button"
          class="px-4 py-2 font-mono text-[11px] uppercase tracking-[0.05em] text-[var(--color-action-primary)] border border-[#1F18141F] rounded-md hover:bg-[#1F18140A]"
          onClick={addEmbed}
        >
          Add
        </button>
      </div>
      <Show when={error()}>
        <p class="font-mono text-[11px] leading-[16px] text-[var(--color-accent-red)]">{error()}</p>
      </Show>
      <Show when={props.embeds.length > 0}>
        <div class="flex flex-col gap-2">
          <For each={props.embeds}>
            {(embed, index) => (
              <div class="flex items-center justify-between rounded-md bg-[#1F18140A] px-3 py-2">
                <div class="flex flex-col">
                  <span class="font-mono text-[11px] uppercase tracking-[0.05em] text-[#857A70]">
                    {embed.platform}
                  </span>
                  <span class="font-mono text-[12px] text-[#1F1814] truncate max-w-[420px]">
                    {embed.url}
                  </span>
                </div>
                <button
                  type="button"
                  class="font-mono text-[11px] uppercase tracking-[0.05em] text-[var(--color-accent-red)] hover:underline"
                  onClick={() => removeAt(index())}
                  aria-label={`Remove ${embed.url}`}
                >
                  Remove
                </button>
              </div>
            )}
          </For>
        </div>
      </Show>
      <p class="font-mono text-[11px] leading-[16px] text-[#B8ADA3]">
        Up to {max()} Spotify, SoundCloud, or YouTube URLs. Platform detected automatically.
      </p>
    </div>
  );
}

export default EmbedUrlsInput;
