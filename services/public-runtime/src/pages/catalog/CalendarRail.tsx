import { For, Show, createMemo } from 'solid-js';
import {
  CALENDAR_WEEKDAY_HEADERS,
  buildCalendarMonthGrid,
  buildLaterMonthCounts,
  formatNumber,
  parseDayKey,
} from './catalogTimeUtils';

export type CalendarSelection =
  | { kind: 'today' }
  | { kind: 'tomorrow' }
  | { kind: 'weekend' }
  | { kind: 'next-week' }
  | { kind: 'day'; dayKey: string }
  | { kind: 'month'; monthKey: string; label: string; isOverflow?: boolean };

interface CalendarRailProps {
  todayKey: string;
  tomorrowKey: string;
  weekendKeys: string[];
  nextWeekKeys: string[];
  selection: CalendarSelection;
  activeDayKey?: string | null;
  countsByDay: Map<string, number>;
  todayCount: number;
  tomorrowCount: number;
  weekendCount: number;
  nextWeekCount: number;
  onSelect: (next: CalendarSelection) => void;
}

export default function CalendarRail(props: CalendarRailProps) {
  const monthGrids = createMemo(() => {
    const parts = parseDayKey(props.todayKey);
    if (!parts) return [];
    const nextMonth = parts.month === 12 ? 1 : parts.month + 1;
    const nextYear = parts.month === 12 ? parts.year + 1 : parts.year;

    const current = buildCalendarMonthGrid(
      parts.year,
      parts.month,
      props.todayKey,
      props.countsByDay,
      { includeYear: false, trimWeeksBeforeToday: true },
    );
    const following = buildCalendarMonthGrid(
      nextYear,
      nextMonth,
      props.todayKey,
      props.countsByDay,
      { includeYear: nextYear !== parts.year, trimWeeksBeforeToday: false },
    );
    return [current, following];
  });

  const laterMonths = createMemo(() =>
    buildLaterMonthCounts(props.todayKey, props.countsByDay),
  );

  const activeShortcut = createMemo<CalendarSelection['kind'] | null>(() => {
    const scrolled = props.activeDayKey;
    if (scrolled) {
      if (scrolled === props.todayKey) return 'today';
      if (scrolled === props.tomorrowKey) return 'tomorrow';
      if (props.weekendKeys.includes(scrolled)) return 'weekend';
      if (props.nextWeekKeys.includes(scrolled)) return 'next-week';
      return null;
    }
    return props.selection.kind;
  });

  const isSelectedDay = (dayKey: string | null) => {
    if (!dayKey) return false;
    if (props.activeDayKey) return dayKey === props.activeDayKey;
    if (props.selection.kind === 'day') return props.selection.dayKey === dayKey;
    if (props.selection.kind === 'today') return dayKey === props.todayKey;
    if (props.selection.kind === 'tomorrow') return dayKey === props.tomorrowKey;
    if (props.selection.kind === 'weekend') return props.weekendKeys.includes(dayKey);
    return false;
  };

  const isActiveLaterMonth = (monthKey: string, isOverflow?: boolean) => {
    const scrolled = props.activeDayKey;
    if (scrolled) {
      const scrolledMonth = scrolled.slice(0, 7);
      if (isOverflow) {
        return scrolledMonth >= monthKey.replace(/\+$/, '');
      }
      return scrolledMonth === monthKey;
    }
    return props.selection.kind === 'month' && props.selection.monthKey === monthKey;
  };

  return (
    <aside class="catalog-calendar-rail" aria-label="Event calendar">
      <div class="catalog-calendar-shortcuts ink-rule">
        <button
          type="button"
          class="catalog-calendar-shortcut"
          classList={{ 'catalog-calendar-shortcut--active': activeShortcut() === 'today' }}
          onClick={() => props.onSelect({ kind: 'today' })}
        >
          <span>Today</span>
          <span class="catalog-tabular">{formatNumber(props.todayCount)}</span>
        </button>
        <button
          type="button"
          class="catalog-calendar-shortcut"
          classList={{ 'catalog-calendar-shortcut--active': activeShortcut() === 'tomorrow' }}
          onClick={() => props.onSelect({ kind: 'tomorrow' })}
        >
          <span>Tomorrow</span>
          <span class="catalog-tabular">{formatNumber(props.tomorrowCount)}</span>
        </button>
        <button
          type="button"
          class="catalog-calendar-shortcut"
          classList={{ 'catalog-calendar-shortcut--active': activeShortcut() === 'weekend' }}
          onClick={() => props.onSelect({ kind: 'weekend' })}
        >
          <span>This weekend</span>
          <span class="catalog-tabular">{formatNumber(props.weekendCount)}</span>
        </button>
        <button
          type="button"
          class="catalog-calendar-shortcut"
          classList={{ 'catalog-calendar-shortcut--active': activeShortcut() === 'next-week' }}
          onClick={() => props.onSelect({ kind: 'next-week' })}
        >
          <span>Next week</span>
          <span class="catalog-tabular">{formatNumber(props.nextWeekCount)}</span>
        </button>
      </div>

      <For each={monthGrids()}>
        {(grid) => (
          <div class="catalog-mini-month">
            <h3 class="catalog-mini-month-title">{grid.label}</h3>
            <div class="catalog-mini-weekdays" aria-hidden="true">
              <For each={CALENDAR_WEEKDAY_HEADERS}>
                {(day) => <span class="catalog-mini-weekday">{day}</span>}
              </For>
            </div>
            <div class="catalog-mini-weeks">
              <For each={grid.weeks}>
                {(week) => (
                  <div class="catalog-mini-week">
                    <For each={week}>
                      {(cell) => (
                        <Show
                          when={cell.dayKey !== null}
                          fallback={<span class="catalog-mini-day catalog-mini-day--empty" />}
                        >
                          <button
                            type="button"
                            class="catalog-mini-day"
                            classList={{
                              'catalog-mini-day--past': cell.isPast,
                              'catalog-mini-day--active': isSelectedDay(cell.dayKey),
                              'catalog-mini-day--zero': !cell.isPast && cell.count === 0,
                            }}
                            disabled={cell.isPast}
                            aria-label={`${cell.dayKey}, ${cell.count} events`}
                            aria-pressed={isSelectedDay(cell.dayKey)}
                            onClick={() =>
                              cell.dayKey &&
                              props.onSelect(
                                cell.dayKey === props.todayKey
                                  ? { kind: 'today' }
                                  : { kind: 'day', dayKey: cell.dayKey },
                              )
                            }
                          >
                            <span class="catalog-mini-day-num">{cell.dayNumber}</span>
                            <Show when={!cell.isPast && cell.count > 0}>
                              <span class="catalog-mini-day-count catalog-tabular">
                                {cell.count}
                              </span>
                            </Show>
                          </button>
                        </Show>
                      )}
                    </For>
                  </div>
                )}
              </For>
            </div>
          </div>
        )}
      </For>

      <div class="catalog-later-months">
        <For each={laterMonths()}>
          {(month) => (
            <button
              type="button"
              class="catalog-later-month-row"
              classList={{
                'catalog-later-month-row--active': isActiveLaterMonth(
                  month.monthKey,
                  month.isOverflow,
                ),
              }}
              onClick={() =>
                props.onSelect({
                  kind: 'month',
                  monthKey: month.monthKey,
                  label: month.label,
                  isOverflow: month.isOverflow,
                })
              }
            >
              <span class="catalog-later-month-name">{month.label}</span>
              <span class="catalog-later-month-count catalog-tabular">
                {formatNumber(month.count)}
              </span>
            </button>
          )}
        </For>
      </div>
    </aside>
  );
}
