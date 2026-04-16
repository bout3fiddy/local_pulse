import ErrorMessage from '@/design-system/primitives/ErrorMessage';

/**
 * Shared "editing an event — save or cancel" action row.
 *
 * Used inside `.event-page-edit-actions` in both `EventPage` (Save/Cancel
 * on the live event edit flow) and `DraftEventPage` (Publish/Cancel on the
 * draft flow). The outer wrapper (e.g. `event-page-actions--mobile` sticky
 * variant) is left to the caller because those positioning rules vary by page.
 *
 * The primary button handles its own loading label — `pendingLabel` replaces
 * `primaryLabel` whenever `pending` is true.
 */

interface EditActionBarProps {
  primaryLabel: string;
  pendingLabel?: string;
  /** Shown in place of `primaryLabel` when the button is mid-action. */
  pending?: boolean;
  /** Disabling rules are page-specific (canPublish, dirty, etc.) — the caller computes this. */
  disabled?: boolean;
  onPrimary: () => void;
  onCancel: () => void;
  /** Optional banner above the buttons; rendered by `ErrorMessage` when non-null. */
  errorMessage?: string | null;
  /** Extra classes appended to the error banner (e.g. `"rounded-lg whitespace-pre-line"`). */
  errorClass?: string;
}

export default function EditActionBar(props: EditActionBarProps) {
  const label = () =>
    props.pending && props.pendingLabel ? props.pendingLabel : props.primaryLabel;

  return (
    <div class="event-page-edit-actions">
      <ErrorMessage
        message={props.errorMessage ?? null}
        variant="banner"
        class={`event-page-save-error${props.errorClass ? ` ${props.errorClass}` : ''}`}
      />
      <button
        type="button"
        class="event-page-btn-primary"
        disabled={props.disabled || props.pending}
        onClick={props.onPrimary}
      >
        {label()}
      </button>
      <button
        type="button"
        class="event-page-btn-secondary"
        onClick={props.onCancel}
      >
        <span>Cancel</span>
      </button>
    </div>
  );
}
