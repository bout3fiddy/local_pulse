import { Show } from 'solid-js';
import EntitySheet from './EntitySheet';
import type { EventEntityDraft } from '@localpulse/api-contracts';

/**
 * Composed "create + edit" overlays for the draft editor's People & Places
 * row. Rendered by `DraftEventPage` once, close to the `Footer` slot, so the
 * sheets float above the rest of the page.
 *
 * Keeps the entity-list plumbing in one place — the caller just hands in the
 * current entities and callbacks that know how to mutate them.
 */

interface DraftEntityOverlaysProps {
  entities: EventEntityDraft[];
  /** Non-null → a create sheet is open. */
  creating: boolean;
  /** Non-null → an edit sheet is open for this index into `entities`. */
  editIndex: number | null;
  onCreateSave: (entity: EventEntityDraft) => void;
  onCreateClose: () => void;
  onEditSave: (idx: number, updated: EventEntityDraft) => void;
  onEditRemove: (idx: number) => void;
  onEditClose: () => void;
}

export default function DraftEntityOverlays(props: DraftEntityOverlaysProps) {
  return (
    <>
      <Show when={props.creating}>
        <EntitySheet
          mode="create"
          onSave={props.onCreateSave}
          onClose={props.onCreateClose}
        />
      </Show>

      <Show when={props.editIndex != null}>
        {(() => {
          const idx = props.editIndex!;
          const entity = props.entities[idx];
          if (!entity) return null;
          return (
            <EntitySheet
              mode="edit"
              entity={entity}
              onSave={(updated) => props.onEditSave(idx, updated)}
              onRemove={() => props.onEditRemove(idx)}
              onClose={props.onEditClose}
            />
          );
        })()}
      </Show>
    </>
  );
}
