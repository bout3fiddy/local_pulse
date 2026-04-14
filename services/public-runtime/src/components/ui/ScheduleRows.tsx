import { For, Show, createMemo, createSignal } from 'solid-js';
import type { JSX } from 'solid-js';
import type { EventDateRange } from '@/types/event';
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
  utcDayIndex,
} from '@/utils/date';
import { formatEventTimeRange } from '@/pages/eventPageTime';

interface ScheduleRowsProps {
  ranges: EventDateRange[] | null | undefined;
  /** Override "now" for deterministic tests. */
  now?: Date;
}

interface Row {
  key: string;
  label: JSX.Element;
  time: JSX.Element;
  isPast?: boolean;
}

const DEFAULT_VISIBLE = 2;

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

  const [expanded, setExpanded] = createSignal(false);
  const hiddenCount = () => Math.max(0, rows().length - DEFAULT_VISIBLE);
  const visibleRows = () => (expanded() ? rows() : rows().slice(0, DEFAULT_VISIBLE));

  return (
    <Show when={rows().length > 0}>
      <div class="schedule-rows">
        <For each={visibleRows()}>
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
        <Show when={hiddenCount() > 0}>
          <button
            type="button"
            class="schedule-rows-show-more"
            onClick={() => setExpanded((x) => !x)}
          >
            {expanded()
              ? 'Hide dates ↑'
              : `Show ${hiddenCount()} more date${hiddenCount() === 1 ? '' : 's'} ↓`}
          </button>
        </Show>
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
          ? utcDayIndex(props.stop!) > utcDayIndex(props.start)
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
