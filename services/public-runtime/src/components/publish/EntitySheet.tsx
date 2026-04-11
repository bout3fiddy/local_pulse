import { For, Show, createMemo, createSignal, onCleanup } from "solid-js";
import { A } from "@solidjs/router";
import type { EventEntityDraft } from "@/pages/publish/eventDraftTypes";
import type { EventSummary } from "@/types/event";
import DateBadge from "@/components/ui/DateBadge";
import ModalShell from "@/components/ui/ModalShell";
import { createEventPath } from "@/utils/event";
import {
  handlePlainTextDrop,
  handlePlainTextPaste,
} from "@/utils/plainTextEditing";
import {
  buildSoundCloudEmbedUrl,
  buildSpotifyEmbedUrl,
} from "@/pages/eventPageEmbeds";
import {
  entityLinkIcon,
  entityLinkLabel,
  getEntitySocialLinks,
  getEntityTypeLabel,
  humanizeEntityRole,
  isVenueEntity,
  normalizeEntityRole,
  type EntityLinkType,
} from "./entityHelpers";
import { ChevronRightIcon, CloseIcon } from "./entityIcons";

export type EntitySheetMode = "view" | "edit" | "create";

export interface EntitySheetProps {
  mode: EntitySheetMode;
  entity?: EventEntityDraft;
  onSave: (entity: EventEntityDraft) => void;
  onRemove?: () => void;
  onClose: () => void;
  relatedEvents?: EventSummary[];
}

const EMPTY_ENTITY: EventEntityDraft = {
  name: "",
  entity_type: "",
  description: null,
  event_role: null,
  social_media: null,
};

export default function EntitySheet(props: EntitySheetProps) {
  const initial = props.entity ?? EMPTY_ENTITY;
  const isEditable = props.mode !== "view";

  const [name, setName] = createSignal(initial.name);
  const [entityType, setEntityType] = createSignal(initial.entity_type);
  const [eventRole, setEventRole] = createSignal(initial.event_role ?? "");
  const [description, setDescription] = createSignal(initial.description ?? "");
  const [socialMedia, setSocialMedia] = createSignal<Record<string, string>>(
    { ...initial.social_media },
  );
  const [addingLink, setAddingLink] = createSignal(false);
  const [nameError, setNameError] = createSignal(false);

  let nameRef: HTMLElement | undefined;
  let originalRoleText = "";
  let originalDescText = initial.description ?? "";
  let errorTimeoutId: number | undefined;
  let focusTimeoutId: number | undefined;

  onCleanup(() => {
    if (errorTimeoutId !== undefined) clearTimeout(errorTimeoutId);
    if (focusTimeoutId !== undefined) clearTimeout(focusTimeoutId);
  });

  const isVenue = createMemo(() =>
    isVenueEntity({
      ...initial,
      entity_type: entityType(),
    }),
  );

  const typeLabel = createMemo(() =>
    isEditable
      ? humanizeEntityRole(eventRole() || entityType())
      : getEntityTypeLabel(initial),
  );

  const links = createMemo(() => {
    const sm = socialMedia();
    if (!sm || Object.keys(sm).length === 0) return [];
    return getEntitySocialLinks({ ...initial, social_media: sm });
  });

  const spotifyEmbed = createMemo(() => {
    const url = socialMedia().spotify;
    return url ? buildSpotifyEmbedUrl(url) : null;
  });

  const soundcloudEmbed = createMemo(() => {
    const url = socialMedia().soundcloud;
    return url ? buildSoundCloudEmbedUrl(url) : null;
  });

  const canSave = () =>
    name().trim().length > 0 && entityType().trim().length > 0;

  const commit = () => {
    if (!canSave()) {
      if (!name().trim()) {
        nameRef?.focus();
        nameRef?.classList.add("entity-sheet-name--error");
        setNameError(true);
        errorTimeoutId = window.setTimeout(() => {
          nameRef?.classList.remove("entity-sheet-name--error");
          setNameError(false);
        }, 600);
      }
      return;
    }
    const sm = socialMedia();
    props.onSave({
      name: name().trim(),
      entity_type: entityType().trim(),
      description: description().trim() || null,
      event_role: normalizeEntityRole(eventRole()) || null,
      social_media: Object.keys(sm).length > 0 ? sm : null,
    });
  };

  const addSocialLink = (key: string, url: string) => {
    const k = key.trim().toLowerCase();
    const u = url.trim();
    if (!k || !u) return;
    setSocialMedia((prev) => ({ ...prev, [k]: u }));
    setAddingLink(false);
  };

  const removeSocialLink = (key: string) => {
    setSocialMedia((prev) => {
      const next = { ...prev };
      delete next[key];
      return next;
    });
  };

  const updateSocialLink = (key: string, url: string) => {
    if (!url) {
      removeSocialLink(key);
      return;
    }
    setSocialMedia((prev) => ({ ...prev, [key]: url }));
  };

  return (
    <ModalShell
      open
      onOpenChange={(open) => {
        if (!open) props.onClose();
      }}
      overlayClass="entity-sheet-overlay"
      containerClass="entity-sheet-container"
      contentClass="entity-sheet"
    >
      {/* Header: type pill + close */}
      <div class="entity-sheet-header">
        <Show
          when={isEditable}
          fallback={
            <Show when={typeLabel()}>
              <span class="entity-sheet-type">{typeLabel()}</span>
            </Show>
          }
        >
          <span
            class="entity-sheet-type"
            contentEditable={true}
            data-placeholder="Type (e.g. dj, venue, artist)"
            onPaste={handlePlainTextPaste}
            onDrop={handlePlainTextDrop}
            onFocus={(e) => {
              originalRoleText = e.currentTarget.textContent ?? "";
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                e.currentTarget.blur();
              }
              if (e.key === "Escape") {
                e.preventDefault();
                e.stopPropagation();
                e.currentTarget.textContent = originalRoleText;
                e.currentTarget.blur();
              }
            }}
            onInput={(e) => setEntityType(e.currentTarget.textContent ?? "")}
            ref={(el) => {
              if (initial.entity_type) el.textContent = initial.entity_type;
            }}
          />
        </Show>
        <button
          type="button"
          class="entity-sheet-close"
          onClick={props.onClose}
          aria-label="Close"
        >
          <CloseIcon />
        </button>
      </div>

      {/* Info: name / role / description */}
      <div class="entity-sheet-info">
        <Show
          when={isEditable}
          fallback={<h2 class="entity-sheet-name">{name()}</h2>}
        >
          <h2
            ref={(el) => {
              nameRef = el;
              if (initial.name) el.textContent = initial.name;
              if (props.mode === "create") {
                focusTimeoutId = window.setTimeout(() => el.focus(), 50);
              }
            }}
            class="entity-sheet-name entity-sheet-name--create"
            classList={{ "entity-sheet-name--error": nameError() }}
            contentEditable={true}
            data-placeholder="Name"
            onPaste={handlePlainTextPaste}
            onDrop={handlePlainTextDrop}
            onInput={(e) => setName(e.currentTarget.textContent ?? "")}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                e.currentTarget.blur();
              }
            }}
          />
        </Show>

        <Show when={!isEditable && eventRole()}>
          <span class="entity-sheet-role-label">
            {humanizeEntityRole(eventRole())}
          </span>
        </Show>

        <Show when={isEditable}>
          <input
            type="text"
            class="entity-sheet-role-input"
            placeholder="Role (e.g. headliner, DJ, speaker)"
            value={eventRole()}
            onInput={(e) => setEventRole(e.currentTarget.value)}
          />
        </Show>

        <Show when={description() || isEditable}>
          <Show
            when={isEditable}
            fallback={
              <div class="entity-sheet-description">
                <For each={description().split("\n\n")}>
                  {(para) => <p>{para}</p>}
                </For>
              </div>
            }
          >
            <div
              ref={(el) => {
                if (initial.description) el.innerText = initial.description;
              }}
              class="entity-sheet-description entity-sheet-description-editable"
              contentEditable={true}
              data-placeholder="Add a description..."
              onPaste={handlePlainTextPaste}
              onDrop={handlePlainTextDrop}
              onFocus={(e) => {
                originalDescText = e.currentTarget.innerText;
              }}
              onInput={(e) => setDescription(e.currentTarget.innerText)}
              onKeyDown={(e) => {
                if (e.key === "Escape") {
                  e.preventDefault();
                  e.stopPropagation();
                  e.currentTarget.innerText = originalDescText;
                  e.currentTarget.blur();
                }
              }}
            />
          </Show>
        </Show>
      </div>

      {/* Social links — view: big round buttons. Edit: editor. */}
      <Show
        when={isEditable}
        fallback={
          <Show when={links().length > 0}>
            <div class="entity-sheet-actions">
              <For each={links()}>
                {(link) => {
                  const label = entityLinkLabel(link.type);
                  return (
                    <a
                      class="entity-sheet-action-btn"
                      href={link.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      title={label}
                    >
                      {entityLinkIcon(link.type)}
                      <span>{label}</span>
                    </a>
                  );
                }}
              </For>
            </div>
          </Show>
        }
      >
        <div class="entity-sheet-links-editor">
          <span class="entity-sheet-links-label">Social Links</span>
          <For each={Object.keys(socialMedia())}>
            {(key) => (
              <div class="entity-sheet-link-row">
                <span class="entity-sheet-link-key">{key}</span>
                <input
                  type="url"
                  class="entity-sheet-link-input"
                  value={socialMedia()[key] ?? ""}
                  onBlur={(e) => updateSocialLink(key, e.currentTarget.value)}
                />
                <button
                  type="button"
                  class="entity-sheet-link-remove"
                  onClick={() => removeSocialLink(key)}
                  aria-label={`Remove ${key}`}
                >
                  &times;
                </button>
              </div>
            )}
          </For>
          <Show
            when={addingLink()}
            fallback={
              <button
                type="button"
                class="entity-sheet-action-btn"
                onClick={() => setAddingLink(true)}
              >
                + Add link
              </button>
            }
          >
            <form
              class="entity-sheet-add-link-form"
              onSubmit={(e) => {
                e.preventDefault();
                const data = new FormData(e.currentTarget);
                addSocialLink(
                  (data.get("key") as string) ?? "",
                  (data.get("url") as string) ?? "",
                );
              }}
            >
              <input
                name="key"
                type="text"
                class="entity-sheet-link-input"
                placeholder="Platform (e.g. instagram)"
                autofocus
                onKeyDown={(e) => {
                  if (e.key === "Escape") {
                    e.preventDefault();
                    setAddingLink(false);
                  }
                }}
              />
              <input
                name="url"
                type="url"
                class="entity-sheet-link-input"
                placeholder="https://…"
                onKeyDown={(e) => {
                  if (e.key === "Escape") {
                    e.preventDefault();
                    setAddingLink(false);
                  }
                }}
              />
              <div class="entity-sheet-add-link-buttons">
                <button type="submit" class="entity-sheet-action-btn">
                  Add
                </button>
                <button
                  type="button"
                  class="entity-sheet-action-btn"
                  onClick={() => setAddingLink(false)}
                >
                  Cancel
                </button>
              </div>
            </form>
          </Show>
        </div>
      </Show>

      {/* Embed player */}
      <Show when={spotifyEmbed() || soundcloudEmbed()}>
        <div class="entity-sheet-embed">
          <iframe
            src={(spotifyEmbed() ?? soundcloudEmbed())!}
            width="100%"
            height={spotifyEmbed() ? "152" : "166"}
            allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture"
            loading="lazy"
            style="border-radius: 12px; border: 0;"
          />
        </div>
      </Show>

      {/* Upcoming events rail (venues only) */}
      <Show
        when={
          isVenue() &&
          props.relatedEvents &&
          props.relatedEvents.length > 0
        }
      >
        <div class="entity-sheet-upcoming">
          <span class="entity-sheet-upcoming-label">
            Upcoming at {name()}
          </span>
          <For each={props.relatedEvents}>
            {(ev) => (
              <A
                class="entity-sheet-event-row"
                href={createEventPath(ev)}
                onClick={props.onClose}
              >
                <div class="entity-sheet-date-badge">
                  <DateBadge
                    datetime={ev.event_datetime}
                    datetimes={ev.event_datetimes}
                  />
                </div>
                <div class="entity-sheet-event-info">
                  <span class="entity-sheet-event-title">{ev.title}</span>
                  <Show when={ev.event_type}>
                    <span class="entity-sheet-event-type">
                      {ev.event_type}
                    </span>
                  </Show>
                </div>
                <div class="entity-sheet-event-chevron">
                  <ChevronRightIcon />
                </div>
              </A>
            )}
          </For>
        </div>
      </Show>

      {/* Action buttons (edit/create only) */}
      <Show when={isEditable}>
        <div class="entity-sheet-create-actions">
          <button
            type="button"
            class="entity-sheet-action-btn entity-sheet-action-btn--primary"
            disabled={!canSave()}
            onClick={commit}
          >
            {props.mode === "create" ? "Add" : "Save"}
          </button>
          <Show when={props.mode === "edit" && props.onRemove}>
            <button
              type="button"
              class="entity-sheet-action-btn"
              onClick={props.onRemove}
            >
              Remove
            </button>
          </Show>
          <button
            type="button"
            class="entity-sheet-action-btn"
            onClick={props.onClose}
          >
            Cancel
          </button>
        </div>
      </Show>

      <div class="entity-sheet-spacer" />
    </ModalShell>
  );
}

export type { EntityLinkType };
