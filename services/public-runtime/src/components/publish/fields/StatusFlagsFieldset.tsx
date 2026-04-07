import { createUniqueId } from 'solid-js';

interface StatusFlagsFieldsetProps {
  isCancelled: boolean;
  isSoldOut: boolean;
  isPostponed: boolean;
  onChange: (patch: Partial<{ is_cancelled: boolean; is_sold_out: boolean; is_postponed: boolean }>) => void;
}

function StatusFlagsFieldset(props: StatusFlagsFieldsetProps) {
  const baseId = createUniqueId();

  return (
    <fieldset class="flex flex-col gap-2 border border-[#1F18141F] rounded-lg p-4">
      <legend class="font-mono text-sm font-medium text-[#1F1814] tracking-[0.05em] px-1">
        Status
      </legend>
      <label
        for={`${baseId}-cancelled`}
        class="inline-flex items-center gap-2 font-mono text-[12px] text-[#1F1814]"
      >
        <input
          id={`${baseId}-cancelled`}
          type="checkbox"
          checked={props.isCancelled}
          onChange={(e) =>
            props.onChange({ is_cancelled: (e.currentTarget as HTMLInputElement).checked })
          }
        />
        Cancelled
      </label>
      <label
        for={`${baseId}-soldout`}
        class="inline-flex items-center gap-2 font-mono text-[12px] text-[#1F1814]"
      >
        <input
          id={`${baseId}-soldout`}
          type="checkbox"
          checked={props.isSoldOut}
          onChange={(e) =>
            props.onChange({ is_sold_out: (e.currentTarget as HTMLInputElement).checked })
          }
        />
        Sold out
      </label>
      <label
        for={`${baseId}-postponed`}
        class="inline-flex items-center gap-2 font-mono text-[12px] text-[#1F1814]"
      >
        <input
          id={`${baseId}-postponed`}
          type="checkbox"
          checked={props.isPostponed}
          onChange={(e) =>
            props.onChange({ is_postponed: (e.currentTarget as HTMLInputElement).checked })
          }
        />
        Postponed
      </label>
    </fieldset>
  );
}

export default StatusFlagsFieldset;
