import { Show, type Accessor } from 'solid-js';
import type { EventDetail } from '@localpulse/api-contracts';
import type { EventPageEditSession } from '../useEditSession';
import StatusFlagsEditor from '@/components/editors/StatusFlagsEditor';
import StatusBadge from './StatusBadge';

const STATUS_FLAG_KEY = {
  cancelled: 'is_cancelled',
  soldOut: 'is_sold_out',
  postponed: 'is_postponed',
} as const;

type StatusFlagName = keyof typeof STATUS_FLAG_KEY;
type StatusFlagKey = (typeof STATUS_FLAG_KEY)[StatusFlagName];

interface EventPageStatusFlagsRowProps {
  detail: Accessor<EventDetail | null>;
  hasStatusFlags: Accessor<boolean>;
  editSession: EventPageEditSession;
}

export default function EventPageStatusFlagsRow(
  props: EventPageStatusFlagsRowProps,
) {
  const flag = (key: StatusFlagKey) =>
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
            cancelled={() => flag(STATUS_FLAG_KEY.cancelled)}
            soldOut={() => flag(STATUS_FLAG_KEY.soldOut)}
            postponed={() => flag(STATUS_FLAG_KEY.postponed)}
            onToggle={(name: StatusFlagName) => {
              const key = STATUS_FLAG_KEY[name];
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
