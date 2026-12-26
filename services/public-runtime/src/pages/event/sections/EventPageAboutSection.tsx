import { For, Show, type Accessor } from 'solid-js';
import EmbedIframe from '@/components/ui/EmbedIframe';
import { renderInlineMarkdown } from '../richText';

interface EventPageAboutSectionProps {
  aboutExtraParagraphs: Accessor<string[]>;
  embedUrls: Accessor<string[]>;
}

export default function EventPageAboutSection(
  props: EventPageAboutSectionProps,
) {
  const shouldShow = () =>
    props.aboutExtraParagraphs().length > 0 || props.embedUrls().length > 0;

  return (
    <Show when={shouldShow()}>
      <div class="event-page-section">
        <span class="event-page-section-label">About this event</span>
        <div class="event-page-section-body event-page-about-prose">
          <For each={props.aboutExtraParagraphs()}>
            {(para) => <p innerHTML={renderInlineMarkdown(para)} />}
          </For>
          <For each={props.embedUrls()}>
            {(url) => <EmbedIframe url={url} />}
          </For>
        </div>
      </div>
    </Show>
  );
}
