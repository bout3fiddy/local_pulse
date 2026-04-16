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
 * `<ContentEditableField>` wrapper that fires `onCommitIfChanged` only when
 * the blurred text differs from the text captured at mount. Prevents an
 * untouched-then-blurred editor from overwriting server data with an empty
 * string (e.g. nulling out `lineup_text` and breaking the display fallback).
 *
 * Relies on caller unmount/remount across edit-mode toggles to re-capture.
 */
export default function SnapshotContentEditable(
  props: SnapshotContentEditableProps,
) {
  let initialSnapshot = '';
  return (
    <ContentEditableField
      ref={(el) => {
        // Trim on capture so the onCommit comparison is symmetric. Server
        // values with trailing whitespace otherwise looked "changed" when
        // the user only trimmed it — a spurious commit that wrote back
        // what was effectively the same text.
        initialSnapshot = props.initial.trim();
        el.innerText = props.initial;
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
