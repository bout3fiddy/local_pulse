/**
 * Flatten `EventInput.description.{intro,lineup_focus,experience_focus}`
 * into the wire `EventDraftData` shape (`description: string` +
 * `description_paragraphs: [lineup_focus, experience_focus]`). The
 * order is load-bearing: every existing audit reads
 * `description_paragraphs[0]` and `[1]` by index.
 */

import type { EventDraftData } from "@localpulse/api-contracts";

import type { EventInput } from "../schema/event-input";

export function mapInputToWire(input: EventInput): EventDraftData {
  const { description, ...rest } = input;
  return {
    ...rest,
    description: description.intro,
    description_paragraphs: [
      description.lineup_focus,
      description.experience_focus,
    ],
  };
}
