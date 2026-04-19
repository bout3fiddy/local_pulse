/**
 * Re-export shim — schema-section / editable-field constants live in
 * `@localpulse/api-contracts/docs` so the backend can surface them to agents
 * without depending on the CLI package.
 */
export {
  SCHEMA_SECTIONS,
  EDITABLE_EVENT_FIELDS,
} from "@localpulse/api-contracts/docs";
