import { Show, type Accessor } from 'solid-js';

interface EventPagePricingFieldProps {
  pricingLabel: Accessor<string | null>;
}

export default function EventPagePricingField(
  props: EventPagePricingFieldProps,
) {
  return (
    <Show when={props.pricingLabel()}>
      <span class="event-page-pricing">{props.pricingLabel()}</span>
    </Show>
  );
}
