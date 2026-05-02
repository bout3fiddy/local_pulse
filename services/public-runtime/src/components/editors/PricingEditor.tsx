import { Show, For, type Accessor } from "solid-js";
import type { Pricing } from "@localpulse/api-contracts";
import { CURRENCY_SYMBOLS } from "@/utils/pricing";

export interface PricingEditorValue {
  free?: boolean;
  amount?: string | number | null;
  currency?: string | null;
  /** Pre-existing flag preserved through the editor so events created
   * via CLI/API with unknown pricing round-trip cleanly. The editor UI
   * doesn't expose a toggle; the value comes in from the event row. */
  price_unknown?: boolean;
}

interface PricingEditorProps {
  pricing: Accessor<PricingEditorValue>;
  onUpdate: (patch: PricingEditorValue) => void;
}

/**
 * Normalizes a {@link PricingEditorValue} (in-flight UI shape where
 * `amount` can be a string during typing and `free` may be absent) into
 * the canonical {@link Pricing} wire shape. Callers feed the result to
 * `updateDraft('pricing', …)` / `updateEventData({ pricing: … })`.
 *
 * A string `amount` is parsed to number; only invalid parses (NaN) fall
 * back to `null`. `parseFloat("0")` is a legitimate $0 price and must
 * round-trip as `0`, not `null`.
 */
export function editorValueToPricing(value: PricingEditorValue): Pricing {
  const rawAmount = value.amount;
  let amount: number | null | undefined;
  if (typeof rawAmount === "string") {
    const parsed = Number.parseFloat(rawAmount);
    amount = Number.isNaN(parsed) ? null : parsed;
  } else {
    amount = rawAmount;
  }
  return {
    free: value.free ?? false,
    amount,
    currency: value.currency,
    price_unknown: value.price_unknown ?? false,
  };
}

export default function PricingEditor(props: PricingEditorProps) {
  const current = () => props.pricing();
  const isFree = () => current().free === true;

  return (
    <div class="event-page-pricing-editor">
      <label class="event-page-pricing-toggle">
        <input
          type="checkbox"
          checked={isFree()}
          onChange={(e) => {
            if (e.currentTarget.checked) {
              props.onUpdate({ free: true });
            } else {
              props.onUpdate({ ...current(), free: false });
            }
          }}
        />
        <span>Free event</span>
      </label>
      <Show when={!isFree()}>
        <div class="event-page-pricing-fields">
          <input
            type="number"
            class="event-page-pricing-input"
            placeholder="Price"
            min="0"
            step="0.01"
            value={
              current().amount !== undefined && current().amount !== null
                ? String(current().amount)
                : ""
            }
            onInput={(e) => {
              const val = e.currentTarget.value;
              const amount = val ? Number(val) : undefined;
              props.onUpdate({
                ...current(),
                amount: amount ?? null,
                free: false,
              });
            }}
          />
          <select
            class="event-page-pricing-currency"
            value={current().currency ?? "EUR"}
            onChange={(e) =>
              props.onUpdate({ ...current(), currency: e.currentTarget.value })
            }
          >
            <For each={Object.keys(CURRENCY_SYMBOLS)}>
              {(code) => <option value={code}>{code}</option>}
            </For>
          </select>
        </div>
      </Show>
    </div>
  );
}
