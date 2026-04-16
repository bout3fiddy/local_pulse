import { Show, type Accessor } from 'solid-js';
import type { EventDetail } from '@/types/event';
import type { EventPageEditSession } from '../useEditSession';
import StatusFlagsEditor from '@/components/editors/StatusFlagsEditor';
import StatusBadge from './StatusBadge';

interface EventPageStatusFlagsRowProps {
  detail: Accessor<EventDetail | null>;
  hasStatusFlags: Accessor<boolean>;
  editSession: EventPageEditSession;
}

export default function EventPageStatusFlagsRow(
  props: EventPageStatusFlagsRowProps,
) {
  const flag = (key: 'is_cancelled' | 'is_sold_out' | 'is_postponed') =>
    props.editSession.draft()[key] ??
    (props.detail()?.event[key] as boolean | undefined) ??
    false;

  const cancelled = () => props.detail()?.event.is_cancelled ?? false;
  const soldOut = () => props.detail()?.event.is_sold_out ?? false;
  const postponed = () => props.detail()?.event.is_postponed ?? false;

  return (
    <Show when={props.hasStatusFlags()}>
      <div class="event-page-status-flags">
        <Show when={props.editSession.isEditing()}>
          <StatusFlagsEditor
            cancelled={() => flag('is_cancelled')}
            soldOut={() => flag('is_sold_out')}
            postponed={() => flag('is_postponed')}
            onToggle={(name) => {
              const key =
                name === 'cancelled'
                  ? 'is_cancelled'
                  : name === 'soldOut'
                    ? 'is_sold_out'
                    : 'is_postponed';
              props.editSession.updateDraft(key, !flag(key));
            }}
          />
        </Show>
        <Show when={!props.editSession.isEditing()}>
          <StatusBadge when={cancelled} variant="cancelled" label="Cancelled" />
          <StatusBadge when={soldOut} variant="sold-out" label="Sold Out" />
          <StatusBadge when={postponed} variant="postponed" label="Postponed" />
        </Show>
      </div>
    </Show>
  );
}
