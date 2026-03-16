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
  event_datetime?: string;
  location?: string;
  ticketing_url?: string;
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
}

export function useEventPageEditSession(
  detail: () => EventDetail | null | undefined,
  posterId: () => string | undefined,
  onSaveSuccess: () => void,
  navigate?: (path: string) => void,
): EventPageEditSession {
  const [isEditing, setIsEditing] = createSignal(false);
  const [draft, setDraft] = createSignal<EventDraft>({});
  const [dirty, setDirty] = createSignal(false);
  const [status, setStatus] = createSignal<EditStatus>('idle');
  const [errorMessage, setErrorMessage] = createSignal<string | null>(null);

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
    if (!id || !dirty()) return;

    const token = getAccessToken();
    if (!token) {
      setStatus('error');
      setErrorMessage('Not authenticated');
      return;
    }

    const patch: EventPatchPayload = {};
    const d = draft();
    if (d.title !== undefined) patch.title = d.title;
    if (d.description !== undefined) patch.description = d.description;
    if (d.event_datetime !== undefined) patch.event_datetime = d.event_datetime;
    if (d.location !== undefined) patch.location = d.location;
    if (d.ticketing_url !== undefined) patch.ticketing_url = d.ticketing_url;

    if (Object.keys(patch).length === 0) return;

    setStatus('saving');
    setErrorMessage(null);

    try {
      const updated = await patchEventDetail(id, patch, token);
      setStatus('saved');
      setDirty(false);

      // If the title changed, the slug changed — navigate to the new canonical URL
      // instead of refetching by the now-stale slug.
      if (patch.title && navigate && updated?.event) {
        const summary = createEventSummaryFromDetail(updated as EventDetail);
        const newPath = createEventPath(summary);
        navigate(newPath);
      } else {
        onSaveSuccess();
      }

      setTimeout(() => {
        if (status() === 'saved') setStatus('idle');
      }, 2000);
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
  };
}
