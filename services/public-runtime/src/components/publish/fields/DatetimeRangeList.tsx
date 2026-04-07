import { For, Show, createUniqueId } from 'solid-js';
import type { EventDateRange } from '@/pages/publish/eventDraftTypes';

interface DatetimeRangeListProps {
  ranges: EventDateRange[];
  onChange: (ranges: EventDateRange[]) => void;
}

/**
 * List of (start, stop?) datetime rows. Add/remove rows freely. The first
 * row's start is what the legacy ``events.event_datetime`` reader uses for
 * the date badge; the full list ends up in ``event_datetime_ranges``.
 *
 * Multi-day rendering is intentionally deferred — the user just submits
 * the structured data and we worry about presentation later.
 */
function DatetimeRangeList(props: DatetimeRangeListProps) {
  const baseId = createUniqueId();

  const updateAt = (index: number, patch: Partial<EventDateRange>) => {
    const next = props.ranges.map((row, i) => (i === index ? { ...row, ...patch } : row));
    props.onChange(next);
  };

  const removeAt = (index: number) => {
    props.onChange(props.ranges.filter((_, i) => i !== index));
  };

  const addRow = () => {
    props.onChange([...props.ranges, { start: '', stop: null }]);
  };

  const toLocalInput = (value: string | null | undefined): string => {
    if (!value) return '';
    // datetime-local expects "YYYY-MM-DDTHH:mm" without timezone.
    // We accept any ISO and strip the timezone segment for display.
    return value.replace(/(:\d\d)([+-Z].*)?$/, '$1').slice(0, 16);
  };

  const fromLocalInput = (value: string): string => {
    // The value is local-naive; pass through verbatim and let the backend
    // interpret as UTC if no offset is present. We could attach the user's
    // local timezone here, but that's deferred to a follow-up.
    return value;
  };

  return (
    <div class="flex flex-col gap-3">
      <label class="font-mono text-sm font-medium text-[#1F1814] tracking-[0.05em]">
        Date &amp; time <span class="text-[var(--color-accent-red)]">*</span>
      </label>
      <Show
        when={props.ranges.length > 0}
        fallback={
          <p class="font-mono text-[11px] leading-[16px] text-[#B8ADA3]">
            No datetimes yet. Click &ldquo;Add date&rdquo; to start.
          </p>
        }
      >
        <For each={props.ranges}>
          {(row, index) => (
            <div class="flex flex-wrap items-end gap-3 rounded-lg border border-[#1F18141F] bg-white p-3">
              <div class="flex-1 min-w-[180px] flex flex-col gap-1">
                <label
                  for={`${baseId}-start-${index()}`}
                  class="font-mono text-[11px] uppercase tracking-[0.05em] text-[#857A70]"
                >
                  Start
                </label>
                <input
                  id={`${baseId}-start-${index()}`}
                  type="datetime-local"
                  value={toLocalInput(row.start)}
                  onInput={(e) =>
                    updateAt(index(), {
                      start: fromLocalInput((e.currentTarget as HTMLInputElement).value),
                    })
                  }
                  class="rounded-md border border-[#1F18141F] bg-white px-3 py-2 font-sans text-[14px] text-[#1F1814] focus:border-[var(--color-accent-cyan)] focus:outline-none"
                />
              </div>
              <div class="flex-1 min-w-[180px] flex flex-col gap-1">
                <label
                  for={`${baseId}-stop-${index()}`}
                  class="font-mono text-[11px] uppercase tracking-[0.05em] text-[#857A70]"
                >
                  Stop (optional)
                </label>
                <input
                  id={`${baseId}-stop-${index()}`}
                  type="datetime-local"
                  value={toLocalInput(row.stop)}
                  onInput={(e) =>
                    updateAt(index(), {
                      stop:
                        (e.currentTarget as HTMLInputElement).value.length > 0
                          ? fromLocalInput((e.currentTarget as HTMLInputElement).value)
                          : null,
                    })
                  }
                  class="rounded-md border border-[#1F18141F] bg-white px-3 py-2 font-sans text-[14px] text-[#1F1814] focus:border-[var(--color-accent-cyan)] focus:outline-none"
                />
              </div>
              <button
                type="button"
                class="px-3 py-2 font-mono text-[11px] uppercase tracking-[0.05em] text-[var(--color-accent-red)] hover:underline"
                onClick={() => removeAt(index())}
                aria-label="Remove date"
              >
                Remove
              </button>
            </div>
          )}
        </For>
      </Show>
      <button
        type="button"
        class="self-start px-3 py-2 font-mono text-[11px] uppercase tracking-[0.05em] text-[var(--color-action-primary)] border border-[#1F18141F] rounded-md hover:bg-[#1F18140A]"
        onClick={addRow}
      >
        + Add date
      </button>
      <p class="font-mono text-[11px] leading-[16px] text-[#B8ADA3]">
        Add one row per occurrence. For multi-day events, add additional rows.
      </p>
    </div>
  );
}

export default DatetimeRangeList;
