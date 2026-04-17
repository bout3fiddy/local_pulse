import { For, Show, createMemo } from 'solid-js';
import type { JSX } from 'solid-js';
import type { EventDateRange } from '@localpulse/api-contracts';
import {
  deriveDateShape,
  groupMultiDayRuns,
  type MultiDayGroup,
} from '@/utils/dateShape';
import {
  formatDayRangeLabel,
  formatRelativeOffset,
  formatShortDayLabel,
  formatTime24h,
  formatTimeRange24h,
  zonedDayIndex,
} from '@/utils/date';
import { formatEventTimeRange } from '@/utils/eventTime';

interface ScheduleRowsProps {
  ranges: EventDateRange[] | null | undefined;
  /** Expanded state is driven by the show-dates toggle in ScheduleSummary.
   * When there's only 1 row (a fully-collapsed uniform multi-day), we render
   * it unconditionally regardless of this flag. */
  expanded?: boolean;
  /** Override "now" for deterministic tests. */
  now?: Date;
}

interface Row {
  key: string;
  label: JSX.Element;
  time: JSX.Element;
  isPast?: boolean;
}

export default function ScheduleRows(props: ScheduleRowsProps) {
  const shape = createMemo(() => deriveDateShape(props.ranges));

  const rows = createMemo<Row[]>(() => {
    const s = shape();
    if (s.kind === 'multi-day') {
      return multiDayRows(groupMultiDayRuns(s.ranges));
    }
    if (s.kind === 'cluster') {
      return clusterRows(s.ranges, props.now ?? new Date());
    }
    return [];
  });

  /**
   * Collapse rule: when there are 2+ rows, render nothing unless `expanded`
   * is true. The toggle lives in ScheduleSummary. A single-row schedule
   * (e.g. a fully-uniform multi-day collapsed to "Fri 18 – Sat 19") renders
   * unconditionally — no toggle needed for one row.
   */
  const shouldRender = () =>
    rows().length === 1 || (rows().length >= 2 && !!props.expanded);

  return (
    <Show when={shouldRender()}>
      <div class="schedule-rows">
        <For each={rows()}>
          {(row) => (
            <div
              class="schedule-rows-row"
              classList={{ 'schedule-rows-past': !!row.isPast }}
            >
              <span class="schedule-rows-label">{row.label}</span>
              <span class="schedule-rows-time">{row.time}</span>
            </div>
          )}
        </For>
      </div>
    </Show>
  );
}

function multiDayRows(groups: MultiDayGroup[]): Row[] {
  return groups.map((group, idx) => {
    const first = group.ranges[0];
    const last = group.ranges[group.ranges.length - 1];
    const label =
      group.kind === 'uniform'
        ? formatDayRangeLabel(first.start, last.start)
        : formatShortDayLabel(first.start);
    return {
      key: `group-${idx}-${first.start}`,
      label,
      time: <RowTime start={first.start} stop={first.stop ?? null} />,
    };
  });
}

function clusterRows(ranges: EventDateRange[], now: Date): Row[] {
  const nowTs = now.getTime();
  const firstFutureIndex = ranges.findIndex(
    (r) => new Date(r.start).getTime() >= nowTs,
  );
  const anchorIndex = firstFutureIndex === -1 ? 0 : firstFutureIndex;
  const anchorIso = ranges[anchorIndex]?.start;

  const spansMonths =
    ranges.length > 1 &&
    monthOf(ranges[0].start) !== monthOf(ranges[ranges.length - 1].start);

  return ranges.map((range, idx) => {
    const isPast = firstFutureIndex !== -1 && idx < firstFutureIndex;
    const labelText = formatShortDayLabel(range.start, { includeMonth: spansMonths });
    let chip: JSX.Element | null = null;
    if (isPast) {
      chip = <span class="schedule-rows-sub-chip">Past</span>;
    } else if (idx === anchorIndex) {
      chip = <span class="schedule-rows-sub-chip">Next up</span>;
    } else if (anchorIso) {
      const offset = formatRelativeOffset(range.start, anchorIso);
      if (offset) {
        chip = <span class="schedule-rows-sub-chip">{offset}</span>;
      }
    }
    return {
      key: `cluster-${idx}-${range.start}`,
      label: (
        <>
          {labelText}
          {chip}
        </>
      ),
      time: <RowTime start={range.start} stop={range.stop ?? null} />,
      isPast,
    };
  });
}

function monthOf(iso: string): number {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return -1;
  return d.getUTCFullYear() * 12 + d.getUTCMonth();
}

interface RowTimeProps {
  start: string;
  stop: string | null;
}

function RowTime(props: RowTimeProps) {
  return (
    <Show
      when={props.stop && props.stop !== props.start}
      fallback={
        <Show when={formatEventTimeRange(props.start)}>
          {formatTime24h(props.start)}
        </Show>
      }
    >
      {(() => {
        const range = formatTimeRange24h(props.start, props.stop!);
        const overnight = range.crossesMidnight
          ? zonedDayIndex(props.stop!) > zonedDayIndex(props.start)
          : false;
        const separator = overnight ? '→' : '–';
        return (
          <>
            {range.startTime} {separator} {range.endTime}
            <Show when={overnight}>
              <span class="schedule-rows-time-overflow"> +1d</span>
            </Show>
          </>
        );
      })()}
    </Show>
  );
}
