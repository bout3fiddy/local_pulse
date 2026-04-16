import { Show } from 'solid-js';

/**
 * Takes raw state values rather than the `flow` object so the component
 * stays decoupled from `useCreateDraftState`.
 */
interface DraftAutosaveBadgeProps {
  saving: boolean;
  /** True whenever the in-memory draft differs from the last saved payload. */
  hasUnsavedChanges: boolean;
  /** Pre-formatted "last saved" time, empty string when never saved. */
  lastSavedLabel: string;
}

export default function DraftAutosaveBadge(props: DraftAutosaveBadgeProps) {
  const visible = () =>
    props.saving || props.hasUnsavedChanges || !!props.lastSavedLabel;

  return (
    <Show when={visible()}>
      <div style={containerStyle}>
        <Show when={props.saving}>
          <span style={{ ...dotStyle, background: '#4ECDC4', animation: 'pulse 1.5s infinite' }} />
          Saving…
        </Show>
        <Show when={!props.saving && props.hasUnsavedChanges}>
          <span style={{ ...dotStyle, background: '#F7B955' }} />
          Unsaved
        </Show>
        <Show when={!props.saving && !props.hasUnsavedChanges && !!props.lastSavedLabel}>
          <span style={{ ...dotStyle, background: '#4ECDC4' }} />
          Saved {props.lastSavedLabel}
        </Show>
      </div>
    </Show>
  );
}

const containerStyle = {
  position: 'fixed' as const,
  bottom: '16px',
  right: '16px',
  display: 'flex',
  'align-items': 'center',
  gap: '6px',
  padding: '6px 12px',
  'border-radius': '8px',
  background: 'rgba(31,24,20,0.85)',
  'font-family': 'var(--font-mono)',
  'font-size': '11px',
  color: 'white',
  'z-index': '50',
};

const dotStyle = {
  width: '6px',
  height: '6px',
  'border-radius': '50%',
};
