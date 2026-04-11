import { For, Show, createMemo } from "solid-js";
import type { EventEntityDraft } from "@/pages/publish/eventDraftTypes";
import { ChevronRightIcon } from "./entityIcons";
import {
  entityAvatarColor,
  entityLinkIcon,
  entityLinkLabel,
  getEntityInitials,
  getEntitySocialLinks,
  getEntitySubtitle,
  getEntityTypeLabel,
  isVenueEntity,
} from "./entityHelpers";

export interface EntityRowProps {
  entity: EventEntityDraft;
  onClick?: () => void;
  onRemove?: () => void;
}

export default function EntityRow(props: EntityRowProps) {
  const view = createMemo(() => {
    const e = props.entity;
    return {
      isVenue: isVenueEntity(e),
      typeLabel: getEntityTypeLabel(e),
      subtitle: getEntitySubtitle(e),
      links: getEntitySocialLinks(e),
      initials: getEntityInitials(e.name),
      bgColor: entityAvatarColor(e.name),
    };
  });

  return (
    <div class="event-page-entity-row-wrapper">
      <div class="event-page-entity-row" onClick={() => props.onClick?.()}>
        <div
          class="event-page-entity-avatar"
          classList={{ "event-page-entity-avatar--round": !view().isVenue }}
          style={view().isVenue ? undefined : { background: view().bgColor }}
        >
          {view().initials}
        </div>
        <div class="event-page-entity-info">
          <div class="event-page-entity-name-row">
            <span class="event-page-entity-name">{props.entity.name}</span>
            <Show when={view().typeLabel}>
              <span class="event-page-entity-type">{view().typeLabel}</span>
            </Show>
          </div>
          <Show when={view().subtitle}>
            <span class="event-page-entity-subtitle">{view().subtitle}</span>
          </Show>
        </div>
        <div class="event-page-entity-actions">
          <For each={view().links}>
            {(link) => (
              <a
                class="event-page-entity-action"
                href={link.url}
                target="_blank"
                rel="noopener noreferrer"
                title={entityLinkLabel(link.type)}
                onClick={(e) => e.stopPropagation()}
              >
                {entityLinkIcon(link.type)}
              </a>
            )}
          </For>
        </div>
        <div class="event-page-entity-chevron">
          <ChevronRightIcon />
        </div>
      </div>
      <Show when={props.onRemove}>
        <button
          type="button"
          class="event-page-entity-remove"
          title="Remove"
          onClick={(e) => {
            e.stopPropagation();
            props.onRemove?.();
          }}
        >
          &times;
        </button>
      </Show>
    </div>
  );
}
