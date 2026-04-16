import { Show } from 'solid-js';
import CompassIcon from '@/components/ui/CompassIcon';

/**
 * "Event not found / couldn't load" empty state rendered by `EventPage` when
 * the detail resource resolves to `null` and is no longer loading.
 *
 * Keeps the Retry and Back actions as slot props so the page owns the
 * navigation decisions (they depend on `refetchDetail` and preview-mode
 * detection that live in the parent).
 */

interface EventPageEmptyProps {
  /** Non-null when a fetch threw; drives the heading + copy + retry affordance. */
  errorMessage: string | null;
  onRetry: () => void;
  onBack: () => void;
}

export default function EventPageEmpty(props: EventPageEmptyProps) {
  return (
    <div class="event-page-empty">
      <div class="event-page-empty-icon">
        <CompassIcon />
      </div>
      <span class="event-page-empty-heading">
        {props.errorMessage ? 'Something went wrong' : 'Event not found'}
      </span>
      <span class="event-page-empty-body">
        {props.errorMessage
          ? "We couldn't load this event."
          : 'This event may have been removed, renamed, or the link you followed might be outdated.'}
      </span>
      <div style="display: flex; gap: 0.5rem; flex-wrap: wrap; justify-content: center;">
        <Show when={props.errorMessage}>
          <button
            type="button"
            class="event-page-empty-cta"
            onClick={props.onRetry}
          >
            Retry
          </button>
        </Show>
        <button
          type="button"
          class="event-page-empty-cta"
          onClick={props.onBack}
        >
          <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <polyline points="15 18 9 12 15 6" />
          </svg>
          Back to events
        </button>
      </div>
    </div>
  );
}

export function InfoSkeleton() {
  return (
    <div class="flex flex-col gap-4" style="animation: modal-overlay-in 0.3s ease">
      <div class="h-4 w-40 rounded" style="background: rgba(31,24,20,0.06)" />
      <div class="h-10 w-72 rounded" style="background: rgba(31,24,20,0.06)" />
      <div class="h-3 w-48 rounded" style="background: rgba(31,24,20,0.06)" />
      <div class="flex gap-2">
        <div class="h-6 w-16 rounded" style="background: rgba(31,24,20,0.06)" />
        <div class="h-6 w-16 rounded" style="background: rgba(31,24,20,0.06)" />
      </div>
    </div>
  );
}
