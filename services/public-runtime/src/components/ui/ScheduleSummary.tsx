import { Match, Show, Switch, createMemo } from 'solid-js';
import type { EventDateRange } from '@localpulse/api-contracts';
import {
  countScheduleRows,
  deriveDateShape,
  uniqueZonedDayCount,
} from '@/utils/dateShape';
import {
  formatMonthDayRange,
  formatTime24h,
  formatTimeRange24h,
  formatWeekdayMonthDay,
} from '@/utils/date';
import { hasSourceMidnightTime } from '@/utils/eventTime';

interface ScheduleSummaryProps {
  ranges: EventDateRange[] | null | undefined;
  /** Whether the rows block is expanded. Drives the show-dates button label. */
  expanded?: boolean;
  /** Optional toggle — when provided together with a row count >= 2, the
   * summary renders a "Show schedule ↓" / "Hide schedule ↑" button beside the
   * mono text. */
  onToggle?: () => void;
  /** For deterministic tests (cluster needs a now reference for row count). */
  now?: Date;
}

/**
 * Compact mono summary line that sits next to the date badge, above the event
 * title. One line per shape plus an inline show-dates button when there are
 * 2+ rows behind it.
 *
 *   Single      Sat December 5  19:00
 *   Time range  Sat December 12  22:00 → 05:00 +1d
 *   Multi-day   December 9 – 13  (5 nights)
 *   Cluster     December 2 – 30  (3 dates)
 *   TBA         Date TBA
 */
export default function ScheduleSummary(props: ScheduleSummaryProps) {
  const shape = createMemo(() => deriveDateShape(props.ranges));

  const showToggle = () =>
    !!props.onToggle && countScheduleRows(props.ranges) >= 2;

  return (
    <span class="schedule-summary">
      <Switch fallback="Date TBA">
        <Match when={shape().kind === 'single' && shape()}>
          {(s) => {
            const start = () => (s() as { kind: 'single'; start: string }).start;
            return (
              <>
                {formatWeekdayMonthDay(start())}
                <Show when={!hasSourceMidnightTime(start())}>
                  {'  '}
                  {formatTime24h(start())}
                </Show>
              </>
            );
          }}
        </Match>

        <Match when={shape().kind === 'time-range' && shape()}>
          {(s) => {
            const node = () =>
              s() as { kind: 'time-range'; start: string; stop: string };
            const range = () => formatTimeRange24h(node().start, node().stop);
            return (
              <>
                {formatWeekdayMonthDay(node().start)}  {formatTime24h(node().start)} → {formatTime24h(node().stop)}
                <Show when={range().crossesMidnight}>{' +1d'}</Show>
              </>
            );
          }}
        </Match>

        <Match when={shape().kind === 'same-day-slots' && shape()}>
          {(s) => {
            const node = () =>
              s() as { kind: 'same-day-slots'; slots: EventDateRange[] };
            return <>{formatWeekdayMonthDay(node().slots[0].start)}</>;
          }}
        </Match>

        <Match when={shape().kind === 'multi-day' && shape()}>
          {(s) => {
            const node = () =>
              s() as { kind: 'multi-day'; ranges: EventDateRange[] };
            return (
              <>
                {formatMonthDayRange(
                  node().ranges[0].start,
                  node().ranges[node().ranges.length - 1].start,
                )}
                {'  ('}
                {node().ranges.length} nights)
              </>
            );
          }}
        </Match>

        <Match when={shape().kind === 'cluster' && shape()}>
          {(s) => {
            const node = () => s() as { kind: 'cluster'; ranges: EventDateRange[] };
            return (
              <>
                {formatMonthDayRange(
                  node().ranges[0].start,
                  node().ranges[node().ranges.length - 1].start,
                )}
                {'  ('}
                {uniqueZonedDayCount(node().ranges)} dates)
              </>
            );
          }}
        </Match>
      </Switch>
      <Show when={showToggle()}>
        <button
          type="button"
          class="schedule-summary-toggle"
          onClick={props.onToggle}
        >
          {props.expanded ? 'Hide schedule ↑' : 'Show schedule ↓'}
        </button>
      </Show>
    </span>
  );
}
