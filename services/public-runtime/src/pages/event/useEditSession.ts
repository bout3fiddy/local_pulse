import { createSignal, onCleanup } from 'solid-js';
import type { EventDetail } from '@localpulse/api-contracts';
import type { EventPatchPayload } from '@/lib/api/events';
import { patchEventDetail } from '@/lib/api/events';
import { getAccessToken } from '@/stores/auth';
import { createEventSummaryFromDetail, createEventPath } from '@/utils/event';

export type EditStatus = 'idle' | 'saving' | 'saved' | 'error';

/** Draft state for an in-progress event edit. Same shape as the patch payload. */
export type EventDraft = EventPatchPayload;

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

export interface EventPageEditCallbacks {
  onSaveSuccess: () => void | Promise<void>;
  navigate?: (path: string) => void;
  onCancel?: () => void;
}

export function useEventPageEditSession(
  detail: () => EventDetail | null | undefined,
  posterId: () => string | undefined,
  callbacks: EventPageEditCallbacks,
): EventPageEditSession {
  const { onSaveSuccess, navigate, onCancel } = callbacks;
  const [isEditing, setIsEditing] = createSignal(false);
  const [draft, setDraft] = createSignal<EventDraft>({});
  const [dirty, setDirty] = createSignal(false);
  const [status, setStatus] = createSignal<EditStatus>('idle');
  const [errorMessage, setErrorMessage] = createSignal<string | null>(null);

  let preSaveHook: (() => Promise<void>) | null = null;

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
    if (!id || status() === 'saving') return;

    // Blur first so contentEditable onBlur handlers flush draft updates
    // before we check dirty(). Without this, title-only edits with focus
    // would appear unsavable because dirty() is still false.
    if (typeof document !== 'undefined') {
      const activeElement = document.activeElement;
      if (activeElement instanceof HTMLElement && activeElement !== document.body) {
        activeElement.blur();
        await Promise.resolve();
      }
    }

    if (!dirty()) return;

    const token = getAccessToken();
    if (!token) {
      setStatus('error');
      setErrorMessage('Not authenticated');
      return;
    }

    setStatus('saving');
    setErrorMessage(null);

    try {
      // Run pre-save hook (e.g. media commit)
      let preSaveCompleted = false;
      if (preSaveHook) {
        await preSaveHook();
        preSaveCompleted = true;
      }

      // Build patch from draft, keeping only fields the user explicitly set
      const d = draft();
      const patch = Object.fromEntries(
        Object.entries(d).filter(([, v]) => v !== undefined)
      ) as EventPatchPayload;

      try {
        // Only patch text fields if there are changes
        if (Object.keys(patch).length > 0) {
          const updated = await patchEventDetail(id, patch, token);

          // If the title changed, the slug changed — navigate to the new canonical URL.
          // Skip onSaveSuccess (refetch) since the old slug is stale; the route
          // change triggers a fresh fetch with the new slug.
          if (patch.title && navigate && updated?.event) {
            const summary = createEventSummaryFromDetail(updated as EventDetail);
            const newPath = createEventPath(summary);
            setStatus('idle');
            exitEditMode();
            navigate(newPath);
            return;
          }
        }
      } catch (patchErr) {
        const base = patchErr instanceof Error ? patchErr.message : 'Save failed';
        const suffix = preSaveCompleted
          ? ' Some changes (media/entities) may have already been saved.'
          : '';
        throw new Error(base + suffix);
      }

      setStatus('idle');
      exitEditMode();
      // Refetch after exiting edit mode — if this fails the save already succeeded
      try { await onSaveSuccess(); } catch { /* data is saved, refetch is best-effort */ }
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
      onCancel?.();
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
    preSaveHook = hook;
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
