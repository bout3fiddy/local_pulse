import { Show, createUniqueId } from 'solid-js';
import type { EventPricing } from '@/pages/publish/eventDraftTypes';

interface PricingFieldProps {
  pricing: EventPricing | null | undefined;
  onChange: (pricing: EventPricing | null) => void;
}

const CURRENCIES = ['EUR', 'USD', 'GBP', 'CHF', 'SEK', 'NOK', 'DKK', 'PLN', 'CZK'];

function PricingField(props: PricingFieldProps) {
  const baseId = createUniqueId();

  const value = (): EventPricing => props.pricing ?? { free: false, amount: null, currency: 'EUR' };

  const update = (patch: Partial<EventPricing>) => {
    const next = { ...value(), ...patch };
    if (!next.free && next.amount == null && !next.currency) {
      props.onChange(null);
      return;
    }
    props.onChange(next);
  };

  return (
    <div class="flex flex-col gap-2">
      <label class="font-mono text-sm font-medium text-[#1F1814] tracking-[0.05em]">Pricing</label>
      <div class="flex items-center gap-3">
        <label
          for={`${baseId}-free`}
          class="inline-flex items-center gap-2 font-mono text-[12px] text-[#1F1814]"
        >
          <input
            id={`${baseId}-free`}
            type="checkbox"
            checked={Boolean(value().free)}
            onChange={(e) => update({ free: (e.currentTarget as HTMLInputElement).checked })}
          />
          Free entry
        </label>
      </div>
      <Show when={!value().free}>
        <div class="flex gap-2">
          <input
            id={`${baseId}-amount`}
            type="number"
            min="0"
            step="0.01"
            value={value().amount ?? ''}
            onInput={(e) => {
              const raw = (e.currentTarget as HTMLInputElement).value;
              update({ amount: raw === '' ? null : Number(raw) });
            }}
            placeholder="Amount"
            class="flex-1 rounded-lg border border-[#1F18141F] bg-white px-3 py-2 font-sans text-[14px] text-[#1F1814] focus:border-[var(--color-accent-cyan)] focus:outline-none"
          />
          <select
            id={`${baseId}-currency`}
            value={value().currency ?? 'EUR'}
            onChange={(e) => update({ currency: (e.currentTarget as HTMLSelectElement).value })}
            class="rounded-lg border border-[#1F18141F] bg-white px-3 py-2 font-sans text-[14px] text-[#1F1814] focus:border-[var(--color-accent-cyan)] focus:outline-none"
          >
            {CURRENCIES.map((code) => (
              <option value={code}>{code}</option>
            ))}
          </select>
        </div>
      </Show>
      <p class="font-mono text-[11px] leading-[16px] text-[#B8ADA3]">
        Lowest ticket price. Toggle &ldquo;Free entry&rdquo; for free events.
      </p>
    </div>
  );
}

export default PricingField;
