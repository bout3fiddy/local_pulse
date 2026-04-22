import {
  EVENT_FIELD_REGISTRY,
  renderEditableFields,
  renderSchemaSections,
} from "../events/field-registry";

export const SCHEMA_SECTIONS = renderSchemaSections(EVENT_FIELD_REGISTRY);
export const EDITABLE_EVENT_FIELDS = renderEditableFields(EVENT_FIELD_REGISTRY);
