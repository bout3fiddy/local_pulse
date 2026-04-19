import { type Accessor, createEffect, createSignal } from 'solid-js';
import type { EventDetail } from '@localpulse/api-contracts';
import {
  detectEmbedPlatform,
  mergeEmbedsForSave,
  resolveToEmbedUrl,
} from '@/lib/embeds';

export type EmbedDraftEntry = {
  url: string;
  platform: string;
  context?: string;
};

/**
 * Transient draft state for the Spotify / SoundCloud / YouTube embed list
 * inside `EventPage`'s edit mode.
 *
 * The backend stores embeds in two places: the user-visible display order
 * (what `extractEmbedUrls` returns) and hidden per-performer entries.
 * We only promote the visible entries to an editable list, then merge back
 * with the hidden ones at save time so nothing is accidentally lost.
 *
 * When `isEditing` is passed, the hook also clears its draft whenever the
 * session exits edit mode — belt-and-suspenders for cases (navigation, route
 * change) where the explicit Cancel path is bypassed.
 */
export function useEventPageEmbedDraft(args: {
  detail: Accessor<EventDetail | null | undefined>;
  embedUrls: Accessor<string[]>;
  /** Writes the new embed list into the parent's edit session. */
  onChange: (next: EmbedDraftEntry[]) => void;
  /** Optional edit-mode signal; when provided, exits drop the draft. */
  isEditing?: Accessor<boolean>;
}) {
  const [draftEmbedUrls, setDraftEmbedUrls] = createSignal<EmbedDraftEntry[] | null>(null);

  /**
   * Lazily materialises the draft list from the current display-order embeds.
   * Idempotent — returns the existing draft if one is already in progress.
   */
  function ensureEmbedDraft(): EmbedDraftEntry[] {
    const existing = draftEmbedUrls();
    if (existing !== null) return existing;

    const visibleUrls = args.embedUrls();
    const eventEmbeds = args.detail()?.event.embed_urls ?? [];
    // For each visible URL: reuse the existing full embed entry when present,
    // or synthesise a bare `{url, platform}` pair for freshly-added URLs.
    const promoted = visibleUrls.map((url) => {
      const match = eventEmbeds.find((e) => e.url === url);
      return match ? { ...match } : { url, platform: detectEmbedPlatform(url) ?? 'unknown' };
    });
    setDraftEmbedUrls(promoted);
    return promoted;
  }

  /** Merge user-visible draft entries with hidden event.embed_urls for save. */
  function embedUrlsForSave(visible: EmbedDraftEntry[]): EmbedDraftEntry[] {
    const hidden = args.detail()?.event.embed_urls ?? [];
    return mergeEmbedsForSave(visible, hidden, args.embedUrls());
  }

  function handleEmbedDelete(index: number): void {
    const next = ensureEmbedDraft().filter((_, i) => i !== index);
    setDraftEmbedUrls(next);
    args.onChange(embedUrlsForSave(next));
  }

  function handleEmbedChange(index: number, newUrl: string): string | null {
    const resolved = resolveToEmbedUrl(newUrl);
    if (!resolved) return 'Not a valid Spotify, SoundCloud, or YouTube URL';
    const next = [...ensureEmbedDraft()];
    next[index] = { ...next[index], ...resolved };
    setDraftEmbedUrls(next);
    args.onChange(embedUrlsForSave(next));
    return null;
  }

  function resetDraft() {
    setDraftEmbedUrls(null);
  }

  if (args.isEditing) {
    const isEditing = args.isEditing;
    createEffect(() => {
      if (!isEditing()) resetDraft();
    });
  }

  return {
    draftEmbedUrls,
    handleEmbedDelete,
    handleEmbedChange,
    resetDraft,
  };
}
