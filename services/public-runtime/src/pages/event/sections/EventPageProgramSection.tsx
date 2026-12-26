import { Show, type Accessor } from 'solid-js';
import { renderInlineMarkdown } from '../richText';

interface EventPageProgramSectionProps {
  lineupText: Accessor<string | null>;
}

export default function EventPageProgramSection(
  props: EventPageProgramSectionProps,
) {
  return (
    <Show when={props.lineupText()}>
      {(text) => (
        <section class="event-page-section ink-rule">
          <h2 class="catalog-section-heading event-page-section-heading">
            Program
          </h2>
          <div class="event-page-prose">
            <p innerHTML={renderInlineMarkdown(text())} />
          </div>
        </section>
      )}
    </Show>
  );
}
