import { Show, createSignal, type Accessor } from 'solid-js';
import type { EventDateRange } from '@localpulse/api-contracts';
import DateBadge from '@/design-system/primitives/DateBadge';
import ScheduleSummary from '@/components/ui/ScheduleSummary';
import ScheduleRows from '@/components/ui/ScheduleRows';
import DateTimeRangesEditor from '@/components/editors/DateTimeRangesEditor';

interface EventPageDateRowProps {
  isEditing: Accessor<boolean>;
  datetime: Accessor<string | null>;
  datetimes: Accessor<string[] | null>;
  effectiveDatetime: Accessor<string | null>;
  effectiveDatetimes: Accessor<string[] | null>;
  effectiveRanges: Accessor<EventDateRange[]>;
  onOpenCalendar: () => void;
  onChangeRanges: (ranges: EventDateRange[]) => void;
}

/**
 * Owns the expanded/collapsed state of the schedule summary so the
 * view-mode `ScheduleRows` list below the tags stays in sync with the
 * summary toggle. Not lifted further because only these two subtrees
 * care about the state.
 */
export default function EventPageDateRow(props: EventPageDateRowProps) {
  const [expanded, setExpanded] = createSignal(false);

  return (
    <>
      <div class="event-page-datetime-group">
        <Show
          when={props.isEditing()}
          fallback={
            <>
              <div class="event-page-date-badge">
                <DateBadge
                  datetime={props.datetime()}
                  datetimes={props.datetimes()}
                  showTba={true}
                  onClick={props.onOpenCalendar}
                />
              </div>
              <div class="event-page-datetime-text">
                <ScheduleSummary
                  ranges={props.effectiveRanges()}
                  expanded={expanded()}
                  onToggle={() => setExpanded((x) => !x)}
                />
              </div>
            </>
          }
        >
          <div class="event-page-date-badge">
            <DateBadge
              datetime={props.effectiveDatetime()}
              datetimes={props.effectiveDatetimes()}
              showTba={true}
            />
          </div>
          <DateTimeRangesEditor
            ranges={props.effectiveRanges}
            onChange={props.onChangeRanges}
          />
        </Show>
      </div>
      <Show when={!props.isEditing()}>
        <ScheduleRows ranges={props.effectiveRanges()} expanded={expanded()} />
      </Show>
    </>
  );
}
