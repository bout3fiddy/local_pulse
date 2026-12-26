import { For, Show, type Accessor } from 'solid-js';
import type { Entity } from '@localpulse/api-contracts';
import {
  getEntityLinks,
  getEntityTypeLabel,
} from '@/components/publish/entityHelpers';
import { stripMarkdownForPlainText } from '../richText';

interface EventPageLineupSectionProps {
  entities: Accessor<Entity[]>;
  performers: Accessor<string[]>;
}

export default function EventPageLineupSection(
  props: EventPageLineupSectionProps,
) {
  const hasEntities = () => props.entities().length > 0;
  // Performers without a detailed entry of their own
  const otherPerformers = () => {
    const nameKey = (name: string) => name.trim().toLowerCase();
    const detailed = new Set(props.entities().map((entity) => nameKey(entity.name)));
    return props.performers().filter((name) => !detailed.has(nameKey(name)));
  };

  return (
    <Show when={hasEntities() || otherPerformers().length > 0}>
      <section class="event-page-section ink-rule">
        <h2 class="catalog-section-heading event-page-section-heading">
          Line-up
        </h2>

        <Show when={hasEntities()}>
          <ul class="event-page-lineup-list">
            <For each={props.entities()}>
              {(entity) => {
                const role = () => getEntityTypeLabel(entity);
                const description = () =>
                  entity.description?.trim()
                    ? stripMarkdownForPlainText(entity.description.trim())
                    : null;
                const links = () => getEntityLinks(entity);

                return (
                  <li class="event-page-lineup-item">
                    <div class="event-page-lineup-header">
                      <span class="event-page-lineup-name">{entity.name}</span>
                      <Show when={role()}>
                        {(r) => (
                          <span class="event-page-lineup-role">{r()}</span>
                        )}
                      </Show>
                    </div>
                    <Show when={description()}>
                      {(desc) => (
                        <p class="event-page-lineup-desc">{desc()}</p>
                      )}
                    </Show>
                    <Show when={links().length > 0}>
                      <div class="event-page-lineup-links">
                        <For each={links()}>
                          {(link) => (
                            <a
                              href={link.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              class="event-page-lineup-link"
                            >
                              {link.label}
                            </a>
                          )}
                        </For>
                      </div>
                    </Show>
                  </li>
                );
              }}
            </For>
          </ul>
        </Show>

        <Show when={otherPerformers().length > 0}>
          <ul class="event-page-performers-list">
            <For each={otherPerformers()}>
              {(performer) => (
                <li class="event-page-performer-item">{performer}</li>
              )}
            </For>
          </ul>
        </Show>
      </section>
    </Show>
  );
}
