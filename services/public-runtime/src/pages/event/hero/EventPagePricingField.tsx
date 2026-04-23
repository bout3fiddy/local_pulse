import { Show, type Accessor } from 'solid-js';
import PricingEditor, {
  type PricingEditorValue,
} from '@/components/editors/PricingEditor';
import type { PricingPayload } from '@/utils/pricing';

interface EventPagePricingFieldProps {
  isEditing: Accessor<boolean>;
  pricingLabel: Accessor<string | null>;
  pricingDraft: Accessor<PricingPayload>;
  onUpdate: (patch: PricingEditorValue) => void;
}

export default function EventPagePricingField(
  props: EventPagePricingFieldProps,
) {
  return (
    <Show
      when={props.isEditing()}
      fallback={
        <Show when={props.pricingLabel()}>
          <span class="event-page-pricing">{props.pricingLabel()}</span>
        </Show>
      }
    >
      <PricingEditor
        pricing={props.pricingDraft}
        onUpdate={(p) => props.onUpdate(p)}
      />
    </Show>
  );
}
