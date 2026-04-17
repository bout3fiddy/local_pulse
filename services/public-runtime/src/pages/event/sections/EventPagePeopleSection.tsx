import { For, Show, type Accessor } from 'solid-js';
import type { Entity } from '@localpulse/api-contracts';
import EntityRow from '@/components/publish/EntityRow';
import { PlusIcon } from '@/components/icons';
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
              <PlusIcon />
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
