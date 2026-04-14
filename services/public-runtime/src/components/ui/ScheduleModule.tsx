import { For, Match, Show, Switch, createMemo } from 'solid-js';
import type { EventDateRange } from '@/types/event';
import { deriveDateShape } from '@/utils/dateShape';
import {
  formatCompactDate,
  formatFullDate,
  formatRelativeDate,
  formatTime24h,
  formatTimeRange24h,
} from '@/utils/date';
import { formatEventTimeRange } from '@/pages/eventPageTime';

interface ScheduleModuleProps {
  /** Canonical (start, stop?) occurrences. Preferred when available. */
  ranges: EventDateRange[] | null | undefined;
  /**
   * Fallbacks for legacy events whose API payload predates the
   * event_datetime_ranges rollout. When `ranges` is present, these are ignored.
   */
  datetimeFallback?: string | null;
  datetimesFallback?: string[] | null;
  /** Optional reference date for relative labels (testing hook). */
  now?: Date;
}

/**
 * Build ranges from the legacy flat fields when the API hasn't populated
 * event_datetime_ranges yet. Stop times are unknown — each entry becomes a
 * bare start.
 */
function rangesFromFallback(
  datetime: string | null | undefined,
  datetimes: string[] | null | undefined,
): EventDateRange[] {
  if (datetimes && datetimes.length > 0) {
    return datetimes.map((start) => ({ start }));
  }
  if (datetime) return [{ start: datetime }];
  return [];
}

export default function ScheduleModule(props: ScheduleModuleProps) {
  const effectiveRanges = createMemo<EventDateRange[]>(() => {
    if (props.ranges && props.ranges.length > 0) return props.ranges;
    return rangesFromFallback(props.datetimeFallback, props.datetimesFallback);
  });

  const shape = createMemo(() => deriveDateShape(effectiveRanges()));

  return (
    <div class="schedule-module">
      <Switch fallback={<span class="schedule-module-tba">Date to be announced</span>}>
        <Match when={shape().kind === 'single' && shape()}>
          {(s) => {
            const start = () => (s() as { kind: 'single'; start: string }).start;
            return (
              <div class="schedule-module-row schedule-module-row--single">
                <span class="schedule-module-date">{formatFullDate(start())}</span>
                <Show when={formatEventTimeRange(start())}>
                  <span class="schedule-module-time">{formatEventTimeRange(start())}</span>
                </Show>
              </div>
            );
          }}
        </Match>

        <Match when={shape().kind === 'time-range' && shape()}>
          {(s) => {
            const node = () =>
              s() as { kind: 'time-range'; start: string; stop: string };
            const range = () => formatTimeRange24h(node().start, node().stop);
            return (
              <div class="schedule-module-row schedule-module-row--single">
                <span class="schedule-module-date">{formatFullDate(node().start)}</span>
                <div class="schedule-module-time-strip" role="group" aria-label="Time range">
                  <div class="schedule-module-time-cell">
                    <span class="schedule-module-time-label">Start</span>
                    <span class="schedule-module-time-value">{range().startTime}</span>
                  </div>
                  <span class="schedule-module-time-sep" aria-hidden="true" />
                  <div class="schedule-module-time-cell">
                    <span class="schedule-module-time-label">End</span>
                    <span class="schedule-module-time-value">
                      {range().endTime}
                      <Show when={range().crossesMidnight}>
                        <span class="schedule-module-time-overflow"> +1d</span>
                      </Show>
                    </span>
                  </div>
                </div>
              </div>
            );
          }}
        </Match>

        <Match when={shape().kind === 'multi-day' && shape()}>
          {(s) => {
            const node = () =>
              s() as { kind: 'multi-day'; ranges: EventDateRange[]; dayCount: number };
            return (
              <div class="schedule-module-stack">
                <div class="schedule-module-header">
                  <span class="schedule-module-heading">
                    {formatCompactDate(node().ranges[0].start)} – {formatCompactDate(node().ranges[node().ranges.length - 1].start)}
                  </span>
                  <span class="schedule-module-chip">{node().dayCount} days</span>
                </div>
                <ul class="schedule-module-list" aria-label="Daily schedule">
                  <For each={node().ranges}>
                    {(range, i) => (
                      <li class="schedule-module-list-row">
                        <span class="schedule-module-list-label">
                          Day {i() + 1}
                          <span class="schedule-module-list-date">
                            {' · '}
                            {formatCompactDate(range.start)}
                          </span>
                        </span>
                        <span class="schedule-module-list-time">
                          <DayRowTime start={range.start} stop={range.stop} />
                        </span>
                      </li>
                    )}
                  </For>
                </ul>
              </div>
            );
          }}
        </Match>

        <Match when={shape().kind === 'cluster' && shape()}>
          {(s) => {
            const node = () => s() as { kind: 'cluster'; ranges: EventDateRange[] };
            const nowRef = () => props.now ?? new Date();
            const upcomingIndex = createMemo(() => {
              const ranges = node().ranges;
              const cutoff = nowRef().getTime();
              for (let i = 0; i < ranges.length; i++) {
                if (new Date(ranges[i].start).getTime() >= cutoff) return i;
              }
              return -1;
            });
            return (
              <div class="schedule-module-stack">
                <div class="schedule-module-header">
                  <span class="schedule-module-heading">
                    Series · {node().ranges.length} dates
                  </span>
                  <Show when={upcomingIndex() >= 0}>
                    <span class="schedule-module-chip schedule-module-chip--accent">
                      Next {formatCompactDate(node().ranges[upcomingIndex()].start)}
                    </span>
                  </Show>
                </div>
                <ul class="schedule-module-list" aria-label="Series dates">
                  <For each={node().ranges}>
                    {(range, i) => (
                      <li
                        class="schedule-module-list-row"
                        classList={{
                          'schedule-module-list-row--next': i() === upcomingIndex(),
                        }}
                      >
                        <span class="schedule-module-list-label">
                          {formatCompactDate(range.start)}
                          <span class="schedule-module-list-relative">
                            {' · '}
                            {i() === upcomingIndex()
                              ? 'Next up'
                              : formatRelativeDate(range.start, nowRef())}
                          </span>
                        </span>
                        <span class="schedule-module-list-time">
                          <DayRowTime start={range.start} stop={range.stop} />
                        </span>
                      </li>
                    )}
                  </For>
                </ul>
              </div>
            );
          }}
        </Match>
      </Switch>
    </div>
  );
}

interface DayRowTimeProps {
  start: string;
  stop?: string | null;
}

function DayRowTime(props: DayRowTimeProps) {
  return (
    <Show
      when={props.stop && props.stop !== props.start}
      fallback={
        <Show when={formatEventTimeRange(props.start)}>
          <span>{formatTime24h(props.start)}</span>
        </Show>
      }
    >
      <span>
        {(() => {
          const range = formatTimeRange24h(props.start, props.stop!);
          return (
            <>
              {range.startTime} – {range.endTime}
              <Show when={range.crossesMidnight}>
                <span class="schedule-module-time-overflow"> +1d</span>
              </Show>
            </>
          );
        })()}
      </span>
    </Show>
  );
}
