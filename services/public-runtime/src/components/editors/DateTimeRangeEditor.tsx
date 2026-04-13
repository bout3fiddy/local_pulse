import { Show, type Accessor } from "solid-js";
import { toDatetimeLocalValue, fromDatetimeLocalValue } from "@/utils/date";

interface DateTimeRangeEditorProps {
  start: Accessor<string | null>;
  end: Accessor<string | null>;
  hasEnd: Accessor<boolean>;
  onStartChange: (iso: string | null) => void;
  onEndChange: (iso: string | null) => void;
  onAddEnd: () => void;
  onRemoveEnd: () => void;
}

export default function DateTimeRangeEditor(props: DateTimeRangeEditorProps) {
  return (
    <div class="event-page-datetime-edit-fields">
      <div class="event-page-datetime-edit-row">
        <input
          type="datetime-local"
          class="event-page-datetime-input"
          value={toDatetimeLocalValue(props.start())}
          onInput={(e) => props.onStartChange(fromDatetimeLocalValue(e.currentTarget.value))}
        />
      </div>
      <Show
        when={props.hasEnd()}
        fallback={
          <button type="button" class="event-page-datetime-add-end" onClick={props.onAddEnd}>
            + End date
          </button>
        }
      >
        <div class="event-page-datetime-edit-row">
          <input
            type="datetime-local"
            class="event-page-datetime-input"
            value={toDatetimeLocalValue(props.end())}
            onInput={(e) => props.onEndChange(fromDatetimeLocalValue(e.currentTarget.value))}
          />
          <button
            type="button"
            class="event-page-datetime-remove-end"
            onClick={props.onRemoveEnd}
            aria-label="Remove end date"
          >
            &times;
          </button>
        </div>
      </Show>
    </div>
  );
}
