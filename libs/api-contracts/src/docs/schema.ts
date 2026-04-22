/**
 * Event-field documentation tables — derived from
 * `EVENT_FIELD_REGISTRY`.
 *
 * `SCHEMA_SECTIONS` groups fields into docs-rendered sections (Core /
 * Discovery / Content / …). `EDITABLE_EVENT_FIELDS` is the flat table
 * rendered on `/dev` "Editable fields". Any drift between this docs
 * data and the Zod schema is caught by the registry's regression test.
 */
import {
  EVENT_FIELD_REGISTRY,
  renderEditableFields,
  renderSchemaSections,
} from "../events/field-registry";

export const SCHEMA_SECTIONS = renderSchemaSections(EVENT_FIELD_REGISTRY);
export const EDITABLE_EVENT_FIELDS = renderEditableFields(EVENT_FIELD_REGISTRY);
