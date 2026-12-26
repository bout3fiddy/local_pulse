import { For, Show, type Accessor } from 'solid-js';
import EmbedIframe from '@/components/ui/EmbedIframe';

interface EventPageEmbedsSectionProps {
  embedUrls: Accessor<string[]>;
}

export default function EventPageEmbedsSection(
  props: EventPageEmbedsSectionProps,
) {
  return (
    <Show when={props.embedUrls().length > 0}>
      <section class="event-page-section ink-rule">
        <h2 class="catalog-section-heading event-page-section-heading">
          Listen and watch
        </h2>
        <div class="event-page-embeds-list">
          <For each={props.embedUrls()}>
            {(url) => <EmbedIframe url={url} />}
          </For>
        </div>
      </section>
    </Show>
  );
}
