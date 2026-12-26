import { For, Show, type Accessor } from 'solid-js';
import type { Entity } from '@localpulse/api-contracts';
import EntityRow from '@/components/publish/EntityRow';

interface EventPagePeopleSectionProps {
  entities: Accessor<Entity[]>;
}

export default function EventPagePeopleSection(
  props: EventPagePeopleSectionProps,
) {
  return (
    <Show when={props.entities().length > 0}>
      <div class="event-page-section">
        <div class="event-page-section-header-row">
          <span class="event-page-section-label">People &amp; Places</span>
        </div>
        <div class="event-page-entities">
          <For each={props.entities()}>
            {(entity) => <EntityRow entity={entity} />}
          </For>
        </div>
      </div>
    </Show>
  );
}
