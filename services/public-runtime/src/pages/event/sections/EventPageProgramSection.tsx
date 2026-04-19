import { Show, type Accessor } from 'solid-js';
import type { EventDetail } from '@localpulse/api-contracts';
import SnapshotContentEditable from '@/components/SnapshotContentEditable';
import type { EventPageEditSession } from '../useEditSession';
import { renderInlineMarkdown } from '../richText';

interface EventPageProgramSectionProps {
  detail: Accessor<EventDetail | null>;
  editSession: EventPageEditSession;
  venueName: Accessor<string | null>;
}

export default function EventPageProgramSection(
  props: EventPageProgramSectionProps,
) {
  const shouldShow = () => {
    const d = props.detail();
    return (
      !!d?.event.lineup_text ||
      (d?.event.performers?.length ?? 0) > 0 ||
      props.editSession.isEditing()
    );
  };

  const viewText = () => {
    const d = props.detail();
    return (
      d?.event.lineup_text ??
      `Featuring ${(d?.event.performers ?? []).join(', ')}${
        props.venueName() ? ` at ${props.venueName()}.` : '.'
      }`
    );
  };

  const initialLineup = () => props.detail()?.event.lineup_text ?? '';

  return (
    <Show when={shouldShow()}>
      <div class="event-page-section">
        <span class="event-page-section-label">Program</span>
        <Show
          when={props.editSession.isEditing()}
          fallback={
            <div class="event-page-section-body">
              <p innerHTML={renderInlineMarkdown(viewText())} />
            </div>
          }
        >
          <div class="event-page-section-body event-page-about-prose">
            <SnapshotContentEditable
              initial={initialLineup()}
              class="event-page-about-editor event-page-editable"
              placeholder="Add performers and lineup details..."
              onCommitIfChanged={(text) =>
                props.editSession.updateDraft('lineup_text', text.trim())
              }
            />
          </div>
        </Show>
      </div>
    </Show>
  );
}
