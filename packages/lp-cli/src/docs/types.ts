/**
 * CLI-only command shapes (`ArgSpec`, `Command`, `Example`, `Mode`). The
 * cross-runtime primitives (`AuditCheck`, `CharterSection`, `EditableField`,
 * `EnvVar`, `ExitCode`, `Flag`, `SchemaSection`) and their values
 * (`AUDIT_CHECKS`, `EXIT_CODES`, `SCHEMA_SECTIONS`, `CHARTER_SECTIONS`,
 * `CHARTER_MD`, ...) live in `@localpulse/api-contracts/docs`.
 *
 * The sibling `audit.ts` / `flags.ts` / `schema.ts` / `charter.ts` /
 * `charter-text.ts` files in this directory are thin re-export shims so
 * existing imports of `@localpulse/cli/docs` (and the per-file paths used
 * inside the CLI) keep working unchanged.
 */

export type {
  AuditCheck,
  CharterSection,
  EditableField,
  EnvVar,
  ExitCode,
  Flag,
  SchemaSection,
} from "@localpulse/api-contracts/docs";

import type { Flag } from "@localpulse/api-contracts/docs";

export type ArgSpec = {
  name: string;
  required?: boolean;
  description: string;
  stdin?: boolean;
};

export type Example = {
  label?: string;
  command: string;
};

export type Mode = {
  flag: string;
  label: string;
  description: string;
};

export type Command = {
  id: string;
  parentId?: string;
  label: string;
  navLabel?: string;
  summary: string;
  description?: string;
  usage: string;
  args?: ArgSpec[];
  flags?: Flag[];
  examples?: Example[];
  modes?: Mode[];
  checklist?: string[];
  flow?: string[];
  mediaTypes?: string[];
  auditBlocks?: boolean;
  subcommands?: string[];
  exitCodesRef?: boolean;
  schemaRef?: boolean;
  auditRef?: boolean;
  editableFieldsRef?: boolean;
  charterRef?: boolean;
  mediaTypesRef?: boolean;
};
