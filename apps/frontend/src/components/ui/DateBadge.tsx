import { Show, createMemo } from 'solid-js';
import { getDateBadgeData } from '@/utils/date';

interface DateBadgeProps {
  datetime: string | null;
  datetimes: string[] | null;
  showTba?: boolean;
  size?: 'default' | 'sm';
}

function DateBadge(props: DateBadgeProps) {
  const data = createMemo(() => getDateBadgeData(props.datetime, props.datetimes));

  return (
    <Show
      when={!data().isTba}
      fallback={
        <Show when={props.showTba}>
          <div
            class="date-badge date-badge-tba"
            classList={{ 'date-badge--sm': props.size === 'sm' }}
          >
            <div class="date-badge-inner">
              <span class="font-mono text-sm font-bold" style={{ color: '#5A4A2A' }}>TBA</span>
            </div>
          </div>
        </Show>
      }
    >
      <div
        class="date-badge"
        classList={{
          'date-badge--sm': props.size === 'sm',
          'has-multiple-dates': data().isMultiDate,
        }}
      >
        <div class="date-badge-inner">
          <div class="flex flex-col items-center">
            <span class="date-badge-month">{data().dates[0]?.month}</span>
            <span class="date-badge-day">{data().dates[0]?.day}</span>
          </div>
          <Show when={data().isMultiDate}>
            <span class="date-badge-separator">-</span>
            <div class="flex flex-col items-center">
              <span class="date-badge-month">{data().dates[1]?.month}</span>
              <span class="date-badge-day">{data().dates[1]?.day}</span>
            </div>
          </Show>
        </div>
      </div>
    </Show>
  );
}

export default DateBadge;
