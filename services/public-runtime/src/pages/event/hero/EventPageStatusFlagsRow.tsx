import { Show, type Accessor } from 'solid-js';
import type { EventDetail } from '@localpulse/api-contracts';
import StatusBadge from './StatusBadge';

interface EventPageStatusFlagsRowProps {
  detail: Accessor<EventDetail | null>;
  hasStatusFlags: Accessor<boolean>;
}

export default function EventPageStatusFlagsRow(
  props: EventPageStatusFlagsRowProps,
) {
  const cancelled = () => props.detail()?.event.is_cancelled ?? false;
  const soldOut = () => props.detail()?.event.is_sold_out ?? false;
  const postponed = () => props.detail()?.event.is_postponed ?? false;

  return (
    <Show when={props.hasStatusFlags()}>
      <div class="event-page-status-flags">
        <StatusBadge when={cancelled} variant="cancelled" label="Cancelled" />
        <StatusBadge when={soldOut} variant="sold-out" label="Sold Out" />
        <StatusBadge when={postponed} variant="postponed" label="Postponed" />
      </div>
    </Show>
  );
}
