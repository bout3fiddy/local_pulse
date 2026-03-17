import { createSignal, onCleanup } from 'solid-js';
import type { EventDetail } from '@/types/event';
import type { EventPatchPayload } from '@/lib/api/events';
import { patchEventDetail } from '@/lib/api/events';
import { getAccessToken } from '@/stores/auth';
import { createEventSummaryFromDetail, createEventPath } from '@/utils/event';

export type EditStatus = 'idle' | 'saving' | 'saved' | 'error';

export interface EventDraft {
  title?: string;
  description?: string;
  event_datetime?: string | null;
  location?: string;
  ticketing_url?: string;
  pricing?: Record<string, unknown>;
  is_cancelled?: boolean;
  is_sold_out?: boolean;
  is_postponed?: boolean;
  atmosphere_tags?: string[];
  overall_theme?: string;
  venue_city?: string;
}

export interface EventPageEditSession {
  isEditing: () => boolean;
  draft: () => EventDraft;
  dirty: () => boolean;
  status: () => EditStatus;
  errorMessage: () => string | null;
  enterEditMode: () => void;
  exitEditMode: () => void;
  updateDraft: <K extends keyof EventDraft>(field: K, value: EventDraft[K]) => void;
  save: () => Promise<void>;
  /** Mark the session dirty from an external source (e.g. media changes). */
  markDirty: () => void;
  /** Register an async hook that runs during save (before text-field patch). */
  registerPreSaveHook: (hook: () => Promise<void>) => void;
}

export function useEventPageEditSession(
  detail: () => EventDetail | null | undefined,
  posterId: () => string | undefined,
  onSaveSuccess: () => void | Promise<void>,
  navigate?: (path: string) => void,
): EventPageEditSession {
  const [isEditing, setIsEditing] = createSignal(false);
  const [draft, setDraft] = createSignal<EventDraft>({});
  const [dirty, setDirty] = createSignal(false);
  const [status, setStatus] = createSignal<EditStatus>('idle');
  const [errorMessage, setErrorMessage] = createSignal<string | null>(null);

  const preSaveHooks: Array<() => Promise<void>> = [];

  function enterEditMode() {
    setDraft({});
    setDirty(false);
    setStatus('idle');
    setErrorMessage(null);
    setIsEditing(true);
  }

  function exitEditMode() {
    if (status() === 'saving') return;
    setIsEditing(false);
    setDraft({});
    setDirty(false);
    setStatus('idle');
    setErrorMessage(null);
  }

  function updateDraft<K extends keyof EventDraft>(field: K, value: EventDraft[K]) {
    setDraft((prev) => ({ ...prev, [field]: value }));
    setDirty(true);
  }

  async function save() {
    const id = posterId();
    if (!id || !dirty() || status() === 'saving') return;

    const token = getAccessToken();
    if (!token) {
      setStatus('error');
      setErrorMessage('Not authenticated');
      return;
    }

    if (typeof document !== 'undefined') {
      const activeElement = document.activeElement;
      if (activeElement instanceof HTMLElement && activeElement !== document.body) {
        activeElement.blur();
        await Promise.resolve();
      }
    }

    setStatus('saving');
    setErrorMessage(null);

    try {
      // Run pre-save hooks (e.g. media commit)
      for (const hook of preSaveHooks) {
        await hook();
      }

      // Build patch from draft, keeping only fields the user explicitly set
      const d = draft();
      const patch = Object.fromEntries(
        Object.entries(d).filter(([, v]) => v !== undefined)
      ) as EventPatchPayload;

      // Only patch text fields if there are changes
      if (Object.keys(patch).length > 0) {
        const updated = await patchEventDetail(id, patch, token);

        // If the title changed, the slug changed — navigate to the new canonical URL
        if (patch.title && navigate && updated?.event) {
          const summary = createEventSummaryFromDetail(updated as EventDetail);
          const newPath = createEventPath(summary);
          await onSaveSuccess();
          setStatus('idle');
          exitEditMode();
          navigate(newPath);
          return;
        }
      }

      setStatus('idle');
      await onSaveSuccess();
      exitEditMode();
    } catch (err) {
      setStatus('error');
      setErrorMessage(err instanceof Error ? err.message : 'Save failed');
    }
  }

  // Page-level keyboard handling
  function handleKeyDown(e: KeyboardEvent) {
    if (!isEditing()) return;
    if (e.key === 'Escape') {
      e.preventDefault();
      exitEditMode();
    }
    if ((e.metaKey || e.ctrlKey) && e.key === 's') {
      e.preventDefault();
      void save();
    }
  }

  if (typeof document !== 'undefined') {
    document.addEventListener('keydown', handleKeyDown);
    onCleanup(() => document.removeEventListener('keydown', handleKeyDown));
  }

  function markDirty() {
    setDirty(true);
  }

  function registerPreSaveHook(hook: () => Promise<void>) {
    preSaveHooks.length = 0;
    preSaveHooks.push(hook);
  }

  return {
    isEditing,
    draft,
    dirty,
    status,
    errorMessage,
    enterEditMode,
    exitEditMode,
    updateDraft,
    save,
    markDirty,
    registerPreSaveHook,
  };
}
