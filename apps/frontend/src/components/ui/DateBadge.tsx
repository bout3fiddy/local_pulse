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
          <div class="date-badge date-badge-tba">
            <span class="font-mono text-sm font-bold text-fg-tertiary">TBA</span>
          </div>
        </Show>
      }
    >
      <div class={`date-badge ${props.size === 'sm' ? 'date-badge--sm' : ''} ${data().isMultiDate ? 'has-multiple-dates' : ''}`}>
        <div class="flex flex-col items-center">
          <span class="date-badge-day">{data().dates[0].day}</span>
          <span class="date-badge-month">{data().dates[0].month}</span>
        </div>
        <Show when={data().isMultiDate}>
          <span class="date-badge-separator">–</span>
          <div class="flex flex-col items-center">
            <span class="date-badge-day">{data().dates[1].day}</span>
            <span class="date-badge-month">{data().dates[1].month}</span>
          </div>
        </Show>
      </div>
    </Show>
  );
}

export default DateBadge;
