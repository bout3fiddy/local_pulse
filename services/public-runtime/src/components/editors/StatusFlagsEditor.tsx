import type { Accessor } from "solid-js";

interface StatusFlagsEditorProps {
  cancelled: Accessor<boolean>;
  soldOut: Accessor<boolean>;
  postponed: Accessor<boolean>;
  onToggle: (flag: "cancelled" | "soldOut" | "postponed") => void;
}

export default function StatusFlagsEditor(props: StatusFlagsEditorProps) {
  return (
    <>
      <button
        type="button"
        class="event-page-status-toggle"
        classList={{ active: props.cancelled() }}
        onClick={() => props.onToggle("cancelled")}
      >
        Cancelled
      </button>
      <button
        type="button"
        class="event-page-status-toggle"
        classList={{ active: props.soldOut() }}
        onClick={() => props.onToggle("soldOut")}
      >
        Sold Out
      </button>
      <button
        type="button"
        class="event-page-status-toggle"
        classList={{ active: props.postponed() }}
        onClick={() => props.onToggle("postponed")}
      >
        Postponed
      </button>
    </>
  );
}
