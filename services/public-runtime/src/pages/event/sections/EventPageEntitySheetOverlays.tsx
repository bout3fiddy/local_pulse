import { Show, type Accessor } from 'solid-js';
import type { Entity } from '@localpulse/api-contracts';
import EntitySheet from '@/components/publish/EntitySheet';
import type { EventPageEditSession } from '../useEditSession';
import type { useEntityMutations } from '../useEntityMutations';

interface EventPageEntitySheetOverlaysProps {
  entities: Accessor<Entity[]>;
  creatingEntity: Accessor<boolean>;
  entitySheetIndex: Accessor<number | null>;
  editSession: EventPageEditSession;
  mutations: ReturnType<typeof useEntityMutations>;
  onCloseCreate: () => void;
  onCloseSheet: () => void;
}

export default function EventPageEntitySheetOverlays(
  props: EventPageEntitySheetOverlaysProps,
) {
  return (
    <>
      <Show when={props.creatingEntity()}>
        <EntitySheet
          mode="create"
          onSave={async (entity) => {
            await props.mutations.add(entity);
            props.onCloseCreate();
          }}
          onClose={props.onCloseCreate}
        />
      </Show>

      <Show when={props.entitySheetIndex() !== null}>
        {(() => {
          const idx = props.entitySheetIndex()!;
          const entity = props.entities()[idx];
          if (!entity) return null;
          const eid = entity.entity_id;
          return (
            <EntitySheet
              mode={props.editSession.isEditing() ? 'edit' : 'view'}
              entity={entity}
              onSave={async (updated) => {
                if (eid === undefined || eid === null) return;
                await props.mutations.patch(eid, updated);
                props.onCloseSheet();
              }}
              onRemove={async () => {
                if (eid === undefined || eid === null) return;
                await props.mutations.remove(eid);
                props.onCloseSheet();
              }}
              onClose={props.onCloseSheet}
            />
          );
        })()}
      </Show>
    </>
  );
}
