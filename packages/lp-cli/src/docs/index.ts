export {
  COMMANDS,
  TOP_LEVEL_COMMANDS,
  ROOT_COMMAND,
  EVENTS_PARENT_COMMAND,
  EVENTS_PUBLISH_COMMAND,
  EVENTS_SEARCH_COMMAND,
  EVENTS_SHOW_COMMAND,
  EVENTS_EDIT_COMMAND,
  DRAFTS_PARENT_COMMAND,
  DRAFTS_LIST_COMMAND,
  DRAFTS_CREATE_COMMAND,
  DRAFTS_EDIT_COMMAND,
  DRAFTS_SCHEMA_COMMAND,
  DRAFTS_LINT_COMMAND,
  DRAFTS_DELETE_COMMAND,
  AUTH_PARENT_COMMAND,
  AUTH_LOGIN_COMMAND,
  AUTH_STATUS_COMMAND,
  AUTH_LOGOUT_COMMAND,
  CONFIG_PARENT_COMMAND,
  CONFIG_SET_COMMAND,
  CONFIG_RESET_COMMAND,
  commandById,
  maybeCommandById,
  commandsSupportingJson,
} from "./commands";

export {
  AUDIT_DESCRIPTION,
  AUDIT_EXAMPLE,
  AUDIT_JSON_NOTE,
  AUDIT_CHECKS,
  PUBLISH_QUALITY_TIPS,
  PUBLISH_MEDIA_TYPES,
} from "./audit";

export { EXIT_CODES, GLOBAL_FLAGS, ENV_VARS } from "./flags";

export { SCHEMA_SECTIONS, EDITABLE_EVENT_FIELDS } from "./schema";

// Charter helpers (used by the devdocs page) live in
// `@localpulse/api-contracts/docs`. The CLI ships audit findings whose
// `charter_anchor` references one of `CHARTER_SECTIONS[*].id`.
export {
  CHARTER_SECTIONS,
  extractCharterSectionFrom,
  parseCharterHeadings,
} from "@localpulse/api-contracts/docs";

export { CLI_VERSION } from "./version";

export { renderHelp, renderHelpById } from "./render-help";

export { HELP_TEXTS } from "./help-texts";

export { buildAgentReference } from "./build-agent-reference";

export type {
  ArgSpec,
  AuditCheck,
  CharterSection,
  Command,
  EditableField,
  EnvVar,
  Example,
  ExitCode,
  Flag,
  Mode,
  SchemaSection,
} from "./types";
