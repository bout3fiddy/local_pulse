import ContentEditableField from '@/components/editors/ContentEditableField';

interface SnapshotContentEditableProps {
  /** Initial text captured on mount; also seeds the rendered element. */
  initial: string;
  /** Fires only when the committed text differs from the captured initial. */
  onCommitIfChanged: (text: string) => void;
  /**
   * Fires on every keystroke. Commonly left undefined so blur is the only
   * write path — that avoids emitting a `[]` / `""` patch when the user
   * focuses an empty editor without typing.
   */
  onInput?: (text: string) => void;
  class?: string;
  placeholder?: string;
}

/**
 * `<ContentEditableField>` wrapper that snapshots the initial text at mount
 * time and fires `onCommitIfChanged` only when the blurred text differs.
 *
 * Replaces the hand-rolled IIFE pattern previously duplicated at the
 * "About this event" and "Program" sections of `EventPage`, where writing
 * an empty string on blur of an untouched field would overwrite server
 * data (e.g. null lineup_text → "" → display fallback breaks).
 *
 * Mount/unmount across `isEditing` toggles re-captures the snapshot, which
 * is what callers rely on.
 */
export default function SnapshotContentEditable(
  props: SnapshotContentEditableProps,
) {
  let initialSnapshot = '';
  return (
    <ContentEditableField
      ref={(el) => {
        initialSnapshot = props.initial;
        el.innerText = initialSnapshot;
      }}
      class={props.class}
      placeholder={props.placeholder}
      onInput={props.onInput}
      onCommit={(text) => {
        if (text.trim() !== initialSnapshot) props.onCommitIfChanged(text);
      }}
    />
  );
}
