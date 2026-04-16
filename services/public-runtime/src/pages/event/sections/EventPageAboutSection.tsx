import { For, Show, type Accessor } from 'solid-js';
import EmbedIframe from '@/components/ui/EmbedIframe';
import EditableEmbed from '@/components/ui/EditableEmbed';
import SnapshotContentEditable from '@/components/SnapshotContentEditable';
import type { EventPageEditSession } from '../useEditSession';
import { renderInlineMarkdown } from '../richText';

interface EventPageAboutSectionProps {
  editSession: EventPageEditSession;
  aboutExtraParagraphs: Accessor<string[]>;
  embedUrls: Accessor<string[]>;
  displayEmbedUrls: Accessor<string[]>;
  onEmbedDelete: (index: number) => void;
  onEmbedChange: (index: number, newUrl: string) => string | null;
}

export default function EventPageAboutSection(
  props: EventPageAboutSectionProps,
) {
  const parseParagraphs = (text: string) =>
    text
      .trim()
      .split(/\n\s*\n/)
      .map((p) => p.trim())
      .filter(Boolean);

  const initialAbout = () => props.aboutExtraParagraphs().join('\n\n');

  const shouldShow = () =>
    props.aboutExtraParagraphs().length > 0 ||
    (props.editSession.isEditing()
      ? props.displayEmbedUrls()
      : props.embedUrls()
    ).length > 0 ||
    props.editSession.isEditing();

  return (
    <Show when={shouldShow()}>
      <div class="event-page-section">
        <span class="event-page-section-label">About this event</span>
        <Show
          when={props.editSession.isEditing()}
          fallback={
            <div class="event-page-section-body event-page-about-prose">
              <For each={props.aboutExtraParagraphs()}>
                {(para) => <p innerHTML={renderInlineMarkdown(para)} />}
              </For>
              <For each={props.embedUrls()}>
                {(url) => <EmbedIframe url={url} />}
              </For>
            </div>
          }
        >
          <div class="event-page-section-body event-page-about-prose">
            <SnapshotContentEditable
              initial={initialAbout()}
              class="event-page-about-editor event-page-editable"
              placeholder="Add more details about this event..."
              onInput={(text) =>
                props.editSession.updateDraft(
                  'description_paragraphs',
                  parseParagraphs(text),
                )
              }
              onCommitIfChanged={(text) =>
                props.editSession.updateDraft(
                  'description_paragraphs',
                  parseParagraphs(text),
                )
              }
            />
            <For each={props.displayEmbedUrls()}>
              {(url, i) => (
                <EditableEmbed
                  url={url}
                  index={i()}
                  onDelete={props.onEmbedDelete}
                  onChange={props.onEmbedChange}
                />
              )}
            </For>
          </div>
        </Show>
      </div>
    </Show>
  );
}
