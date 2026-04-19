import { For, Show, type Accessor } from "solid-js";
import type { EventDateRange } from "@localpulse/api-contracts";
import DateTimeRangeEditor from "./DateTimeRangeEditor";

const DEFAULT_MAX_RANGES = 50;

interface DateTimeRangesEditorProps {
  ranges: Accessor<EventDateRange[]>;
  onChange: (ranges: EventDateRange[]) => void;
  maxRanges?: number;
}

/**
 * Multi-range date/time editor. Wraps the single-range primitive
 * `DateTimeRangeEditor` with an "Add another date" affordance and per-row
 * remove buttons. Each row corresponds to one EventDateRange tuple.
 *
 * Immutable: every change produces a new ranges array passed to `onChange`.
 */
export default function DateTimeRangesEditor(props: DateTimeRangesEditorProps) {
  const maxRanges = () => props.maxRanges ?? DEFAULT_MAX_RANGES;

  const updateRange = (index: number, patch: Partial<EventDateRange>) => {
    const next = props.ranges().map((range, i) => (i === index ? { ...range, ...patch } : range));
    props.onChange(next);
  };

  const setStart = (index: number, iso: string | null) => {
    // Clearing the start of the only row drops the range entirely.
    if (!iso) {
      const current = props.ranges();
      if (current.length <= 1) {
        props.onChange([]);
        return;
      }
      props.onChange(current.filter((_, i) => i !== index));
      return;
    }
    updateRange(index, { start: iso });
  };

  const setStop = (index: number, iso: string | null) => {
    updateRange(index, { stop: iso });
  };

  const addEnd = (index: number) => {
    const current = props.ranges()[index];
    if (!current?.start) return;
    updateRange(index, { stop: current.start });
  };

  const removeEnd = (index: number) => {
    updateRange(index, { stop: null });
  };

  const addRange = () => {
    const current = props.ranges();
    if (current.length >= maxRanges()) return;
    const last = current[current.length - 1];
    const template: EventDateRange = last?.start ? { start: last.start, stop: null } : { start: "", stop: null };
    props.onChange([...current, template]);
  };

  const removeRange = (index: number) => {
    const current = props.ranges();
    if (current.length <= 0) return;
    props.onChange(current.filter((_, i) => i !== index));
  };

  return (
    <div class="event-page-datetime-ranges">
      <For each={props.ranges()}>
        {(range, index) => (
          <div class="event-page-datetime-range-row">
            <DateTimeRangeEditor
              start={() => range.start || null}
              end={() => range.stop ?? null}
              hasEnd={() => range.stop !== null && range.stop !== undefined}
              onStartChange={(iso) => setStart(index(), iso)}
              onEndChange={(iso) => setStop(index(), iso)}
              onAddEnd={() => addEnd(index())}
              onRemoveEnd={() => removeEnd(index())}
            />
            <Show when={props.ranges().length > 1}>
              <button
                type="button"
                class="event-page-datetime-remove-range"
                onClick={() => removeRange(index())}
                aria-label={`Remove date ${index() + 1}`}
              >
                &times;
              </button>
            </Show>
          </div>
        )}
      </For>
      <button
        type="button"
        class="event-page-datetime-add-range"
        onClick={addRange}
        disabled={props.ranges().length >= maxRanges()}
      >
        + Add another date
      </button>
    </div>
  );
}
