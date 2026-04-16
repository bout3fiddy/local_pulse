import { For, Show, type Accessor } from 'solid-js';
import type { Entity } from '@/types/event';
import EntityRow from '@/components/publish/EntityRow';
import type { EventPageEditSession } from '../useEditSession';

interface EventPagePeopleSectionProps {
  entities: Accessor<Entity[]>;
  editSession: EventPageEditSession;
  onOpenEntity: (index: number) => void;
  onStartCreate: () => void;
  onRemoveEntity: (entity: Entity) => void;
}

export default function EventPagePeopleSection(
  props: EventPagePeopleSectionProps,
) {
  return (
    <Show when={props.entities().length > 0 || props.editSession.isEditing()}>
      <div class="event-page-section">
        <div class="event-page-section-header-row">
          <span class="event-page-section-label">People & Places</span>
          <Show when={props.editSession.isEditing()}>
            <button
              type="button"
              class="event-page-add-entity-btn"
              onClick={props.onStartCreate}
            >
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
                stroke-linecap="round"
                stroke-linejoin="round"
                width="14"
                height="14"
              >
                <line x1="12" y1="5" x2="12" y2="19" />
                <line x1="5" y1="12" x2="19" y2="12" />
              </svg>
              <span>Add</span>
            </button>
          </Show>
        </div>
        <div class="event-page-entities">
          <For each={props.entities()}>
            {(entity, idx) => (
              <EntityRow
                entity={entity}
                onClick={() => props.onOpenEntity(idx())}
                onRemove={
                  props.editSession.isEditing()
                    ? () => props.onRemoveEntity(entity)
                    : undefined
                }
              />
            )}
          </For>
        </div>
      </div>
    </Show>
  );
}
