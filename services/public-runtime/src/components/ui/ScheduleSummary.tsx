import { Match, Show, Switch, createMemo } from 'solid-js';
import type { EventDateRange } from '@/types/event';
import { deriveDateShape } from '@/utils/dateShape';
import {
  formatMonthDayRange,
  formatTime24h,
  formatTimeRange24h,
  formatWeekdayMonthDay,
} from '@/utils/date';
import { hasSourceMidnightTime } from '@/pages/eventPageTime';

interface ScheduleSummaryProps {
  ranges: EventDateRange[] | null | undefined;
}

/**
 * Compact mono summary line that sits next to the date badge, above the event
 * title. One line per shape — no prose, no chips, only data-derivable text.
 *
 *   Single      Sat Dec 5 · 20:00
 *   Time range  Sat Dec 12 · 22:00 → 05:00 +1d
 *   Multi-day   Dec 9 – 13 · 5 nights
 *   Cluster     5 dates · Dec 2 – 30
 *   TBA         Date TBA
 */
export default function ScheduleSummary(props: ScheduleSummaryProps) {
  const shape = createMemo(() => deriveDateShape(props.ranges));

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
                  {' · '}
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
                {formatWeekdayMonthDay(node().start)} · {formatTime24h(node().start)} → {formatTime24h(node().stop)}
                <Show when={range().crossesMidnight}>{' +1d'}</Show>
              </>
            );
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
                {' · '}
                {node().ranges.length} nights
              </>
            );
          }}
        </Match>

        <Match when={shape().kind === 'cluster' && shape()}>
          {(s) => {
            const node = () => s() as { kind: 'cluster'; ranges: EventDateRange[] };
            return (
              <>
                {node().ranges.length} dates ·{' '}
                {formatMonthDayRange(
                  node().ranges[0].start,
                  node().ranges[node().ranges.length - 1].start,
                )}
              </>
            );
          }}
        </Match>
      </Switch>
    </span>
  );
}
