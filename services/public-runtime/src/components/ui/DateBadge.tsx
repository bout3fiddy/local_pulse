import { Show, createMemo, type JSX } from 'solid-js';
import { getDateBadgeData } from '@/utils/date';

interface DateBadgeProps {
  datetime: string | null;
  datetimes: string[] | null;
  showTba?: boolean;
  size?: 'default' | 'sm';
  onClick?: () => void;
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
  const isSm = () => props.size === 'sm';
  const isClickable = () => !!props.onClick;

  const handleClick = (e: MouseEvent) => {
    if (!props.onClick) return;
    e.stopPropagation();
    e.preventDefault();
    props.onClick();
  };

  const handleKeyDown: JSX.EventHandlerUnion<HTMLDivElement, KeyboardEvent> = (e) => {
    if (!props.onClick) return;
    if (e.key === 'Enter' || e.key === ' ') {
      e.stopPropagation();
      e.preventDefault();
      props.onClick();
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
      <div class="date-badge-column">
        <span class="date-badge-month">{data().date?.month}</span>
        <span class="date-badge-day">{data().date?.day}</span>
      </div>
    </div>
  );

  const pip = () => (
    <Show when={data().extraCount > 0}>
      <div class="date-badge-pip" aria-label={`${data().extraCount} more date${data().extraCount === 1 ? '' : 's'}`}>
        +{data().extraCount}
      </div>
    </Show>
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
          and the "+N" pip can overflow without touching the badge's
          own overflow:clip. */}
      <Show
        when={isSm() && isClickable()}
        fallback={
          <div
            class="date-badge"
            classList={{
              'date-badge--sm': isSm(),
              'date-badge--interactive': isClickable(),
              'date-badge--has-pip': data().extraCount > 0,
            }}
            {...interactiveProps()}
          >
            {badgeContent()}
            <Show when={isClickable()}>
              <CalHint />
            </Show>
            {pip()}
          </div>
        }
      >
        <div class="date-badge-sm-wrap" {...interactiveProps()}>
          <div
            class="date-badge date-badge--sm"
            classList={{ 'date-badge--has-pip': data().extraCount > 0 }}
          >
            {badgeContent()}
          </div>
          <CalHint />
          {pip()}
        </div>
      </Show>
    </Show>
  );
}

export default DateBadge;
