import { Show, For, createSignal } from 'solid-js';
import type { EventEntityDraft } from '@/pages/publish/eventDraftTypes';

export type EntitySheetProps =
  | {
      mode: 'create';
      entity?: undefined;
      onSave: (entity: EventEntityDraft) => void;
      onRemove?: undefined;
      onClose: () => void;
    }
  | {
      mode: 'edit';
      entity: EventEntityDraft;
      onSave: (entity: EventEntityDraft) => void;
      onRemove: () => void;
      onClose: () => void;
    };

export default function EntitySheet(props: EntitySheetProps) {
  const [name, setName] = createSignal(props.entity?.name ?? '');
  const [entityType, setEntityType] = createSignal(props.entity?.entity_type ?? '');
  const [description, setDescription] = createSignal(props.entity?.description ?? '');
  const [eventRole, setEventRole] = createSignal(props.entity?.event_role ?? '');
  const [socialMedia, setSocialMedia] = createSignal<Record<string, string>>(
    props.entity?.social_media ? { ...props.entity.social_media } : {},
  );
  const [newLinkKey, setNewLinkKey] = createSignal('');
  const [newLinkVal, setNewLinkVal] = createSignal('');

  const canSave = () => name().trim().length > 0 && entityType().trim().length > 0;

  const handleSave = () => {
    if (!canSave()) return;
    const sm = Object.keys(socialMedia()).length > 0 ? socialMedia() : null;
    props.onSave({
      name: name().trim(),
      entity_type: entityType().trim(),
      description: description().trim() || null,
      event_role: eventRole().trim() || null,
      social_media: sm,
    });
  };

  const addSocialLink = () => {
    const key = newLinkKey().trim().toLowerCase();
    const val = newLinkVal().trim();
    if (!key || !val) return;
    setSocialMedia((prev) => ({ ...prev, [key]: val }));
    setNewLinkKey('');
    setNewLinkVal('');
  };

  const removeSocialLink = (key: string) => {
    setSocialMedia((prev) => {
      const next = { ...prev };
      delete next[key];
      return next;
    });
  };

  return (
    <div
      class="event-page-entity-sheet-overlay"
      onClick={(e) => { if (e.target === e.currentTarget) props.onClose(); }}
    >
      <div class="event-page-entity-sheet">
        <div class="event-page-entity-sheet-header">
          <span style={{ 'font-family': 'var(--font-mono)', 'font-size': '11px', 'font-weight': '700', 'text-transform': 'uppercase', 'letter-spacing': '0.1em', color: '#8A7E74' }}>
            {props.mode === 'create' ? 'New entity' : 'Edit entity'}
          </span>
          <button type="button" class="event-page-entity-sheet-close" onClick={props.onClose}>
            &times;
          </button>
        </div>

        <div class="event-page-entity-sheet-info">
          <div
            class="event-page-entity-sheet-name event-page-entity-sheet-name--create"
            contentEditable
            data-placeholder="Name"
            onInput={(e) => setName(e.currentTarget.textContent ?? '')}
            ref={(el) => { if (props.entity?.name) el.textContent = props.entity.name; }}
          />
          <div
            class="event-page-entity-create-type-input"
            contentEditable
            data-placeholder="Type (e.g. dj, venue, artist)"
            onInput={(e) => setEntityType(e.currentTarget.textContent ?? '')}
            ref={(el) => { if (props.entity?.entity_type) el.textContent = props.entity.entity_type; }}
          />
        </div>

        <div
          class="event-page-entity-sheet-desc-editable"
          contentEditable
          data-placeholder="Description (optional)"
          onInput={(e) => setDescription(e.currentTarget.textContent ?? '')}
          ref={(el) => { if (props.entity?.description) el.textContent = props.entity.description; }}
        />

        <div style={{ padding: '0 16px' }}>
          <input
            type="text"
            class="event-page-entity-form-input"
            placeholder="Role (e.g. headliner, DJ, speaker)"
            value={eventRole()}
            onInput={(e) => setEventRole(e.currentTarget.value)}
            style={{ width: '100%' }}
          />
        </div>

        {/* Social media links */}
        <Show when={Object.keys(socialMedia()).length > 0}>
          <div class="event-page-entity-sheet-links-label">Links</div>
          <div class="event-page-entity-sheet-links">
            <For each={Object.entries(socialMedia())}>
              {([key, val]) => (
                <button
                  type="button"
                  class="event-page-entity-sheet-link"
                  title={`${key}: ${val}`}
                  onClick={() => removeSocialLink(key)}
                >
                  <span style={{ 'font-family': 'var(--font-mono)', 'font-size': '9px', 'font-weight': '700', 'text-transform': 'uppercase' }}>
                    {key.slice(0, 2)}
                  </span>
                </button>
              )}
            </For>
          </div>
        </Show>

        <div class="event-page-entity-sheet-add-link">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <line x1="12" y1="5" x2="12" y2="19" />
            <line x1="5" y1="12" x2="19" y2="12" />
          </svg>
          <input
            type="text"
            placeholder="Platform (e.g. instagram)"
            value={newLinkKey()}
            onInput={(e) => setNewLinkKey(e.currentTarget.value)}
            style={{ 'max-width': '120px' }}
          />
          <input
            type="text"
            placeholder="Handle or URL"
            value={newLinkVal()}
            onInput={(e) => setNewLinkVal(e.currentTarget.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') addSocialLink(); }}
          />
        </div>

        <div class="event-page-entity-sheet-spacer" />

        <div class="event-page-entity-sheet-create-actions">
          <button
            type="button"
            class="event-page-entity-sheet-create-btn event-page-entity-sheet-create-btn--primary"
            disabled={!canSave()}
            onClick={handleSave}
          >
            {props.mode === 'create' ? 'Add' : 'Save'}
          </button>
          <Show when={props.mode === 'edit' && props.onRemove}>
            <button
              type="button"
              class="event-page-btn-danger"
              onClick={props.onRemove}
            >
              Remove
            </button>
          </Show>
          <button
            type="button"
            class="event-page-entity-sheet-create-btn event-page-entity-sheet-create-btn--secondary"
            onClick={props.onClose}
          >
            Cancel
          </button>
        </div>
      </div>
    </div>
  );
}
