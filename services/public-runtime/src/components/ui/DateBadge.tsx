import { Show, createMemo, type JSX } from 'solid-js';
import { getDateBadgeData } from '@/utils/date';

interface DateBadgeProps {
  datetime: string | null;
  datetimes: string[] | null;
  showTba?: boolean;
  size?: 'default' | 'sm';
  onClick?: (e: MouseEvent) => void;
}

function CalHint() {
  return (
    <div class="date-badge-cal-hint">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <line x1="12" y1="5" x2="12" y2="19" />
        <line x1="5" y1="12" x2="19" y2="12" />
      </svg>
    </div>
  );
}

function DateBadge(props: DateBadgeProps) {
  const data = createMemo(() => getDateBadgeData(props.datetime, props.datetimes));
  const isSameMonthRange = createMemo(() => data().isMultiDate && data().isSameMonthRange);
  const isSm = () => props.size === 'sm';
  const isClickable = () => !!props.onClick;

  const handleClick = (e: MouseEvent) => {
    if (!props.onClick) return;
    e.stopPropagation();
    e.preventDefault();
    props.onClick(e);
  };

  const handleKeyDown: JSX.EventHandlerUnion<HTMLDivElement, KeyboardEvent> = (e) => {
    if (!props.onClick) return;
    if (e.key === 'Enter' || e.key === ' ') {
      e.stopPropagation();
      e.preventDefault();
      props.onClick(e as unknown as MouseEvent);
    }
  };

  const interactiveProps = () => {
    if (!isClickable()) return {};
    return {
      role: 'button' as const,
      tabIndex: 0,
      'aria-label': 'Add to calendar',
      onClick: handleClick,
      onKeyDown: handleKeyDown,
    };
  };

  const badgeContent = () => (
    <div class="date-badge-inner">
      <Show
        when={isSameMonthRange()}
        fallback={
          <Show
            when={data().isMultiDate}
            fallback={
              <div class="date-badge-column">
                <span class="date-badge-month">{data().dates[0]?.month}</span>
                <span class="date-badge-day">{data().dates[0]?.day}</span>
              </div>
            }
          >
            <div class="date-badge-month date-badge-month-row">
              <span class="date-badge-month-label">{data().dates[0]?.month}</span>
              <span class="date-badge-month-separator">-</span>
              <span class="date-badge-month-label">{data().dates[1]?.month}</span>
            </div>

            <div class="date-badge-day-range date-badge-day-range--split">
              <span class="date-badge-day">{data().dates[0]?.day}</span>
              <span class="date-badge-separator">-</span>
              <span class="date-badge-day">{data().dates[1]?.day}</span>
            </div>
          </Show>
        }
      >
        <span class="date-badge-month">{data().dates[0]?.month}</span>
        <div class="date-badge-day-range">
          <span class="date-badge-day">{data().dates[0]?.day}</span>
          <span class="date-badge-separator">-</span>
          <span class="date-badge-day">{data().dates[1]?.day}</span>
        </div>
      </Show>
    </div>
  );

  return (
    <Show
      when={!data().isTba}
      fallback={
        <Show when={props.showTba}>
          <div
            class="date-badge date-badge-tba"
            classList={{
              'date-badge--sm': isSm(),
              'date-badge--interactive': isClickable() && !isSm(),
            }}
            {...interactiveProps()}
          >
            <div class="date-badge-inner">
              <span class="date-badge-tba-label font-mono text-sm font-bold">TBA</span>
            </div>
          </div>
        </Show>
      }
    >
      {/* SM clickable: wrap in a relative container so the (+) hint
          can overflow without touching the badge's own overflow:clip */}
      <Show
        when={isSm() && isClickable()}
        fallback={
          <div
            class="date-badge"
            classList={{
              'date-badge--sm': isSm(),
              'has-multiple-dates': data().isMultiDate,
              'date-badge--same-month': isSameMonthRange(),
              'date-badge--interactive': isClickable(),
            }}
            {...interactiveProps()}
          >
            {badgeContent()}
            <Show when={isClickable()}>
              <CalHint />
            </Show>
          </div>
        }
      >
        <div class="date-badge-sm-wrap" {...interactiveProps()}>
          <div
            class="date-badge date-badge--sm"
            classList={{
              'has-multiple-dates': data().isMultiDate,
              'date-badge--same-month': isSameMonthRange(),
            }}
          >
            {badgeContent()}
          </div>
          <CalHint />
        </div>
      </Show>
    </Show>
  );
}

export default DateBadge;
