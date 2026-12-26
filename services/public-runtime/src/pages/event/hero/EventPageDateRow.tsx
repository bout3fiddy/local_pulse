import { createSignal, type Accessor } from 'solid-js';
import type { EventDateRange } from '@localpulse/api-contracts';
import DateBadge from '@/design-system/primitives/DateBadge';
import ScheduleSummary from '@/components/ui/ScheduleSummary';
import ScheduleRows from '@/components/ui/ScheduleRows';

interface EventPageDateRowProps {
  datetime: Accessor<string | null>;
  datetimes: Accessor<string[] | null>;
  effectiveRanges: Accessor<EventDateRange[]>;
  onOpenCalendar: () => void;
}

export default function EventPageDateRow(props: EventPageDateRowProps) {
  const [expanded, setExpanded] = createSignal(false);

  return (
    <>
      <div class="event-page-datetime-group">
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
      </div>
      <ScheduleRows ranges={props.effectiveRanges()} expanded={expanded()} />
    </>
  );
}
