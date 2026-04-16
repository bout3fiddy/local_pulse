import { Show, type Accessor } from 'solid-js';

type StatusVariant = 'cancelled' | 'sold-out' | 'postponed';

interface StatusBadgeProps {
  when: Accessor<boolean | null | undefined>;
  variant: StatusVariant;
  label: string;
}

export default function StatusBadge(props: StatusBadgeProps) {
  return (
    <Show when={props.when()}>
      <span
        class={`event-page-status-badge event-page-status-badge--${props.variant}`}
      >
        {props.label}
      </span>
    </Show>
  );
}
