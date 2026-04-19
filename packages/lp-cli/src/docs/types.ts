/**
 * CLI-only command shapes (`ArgSpec`, `Command`, `Example`, `Mode`). The
 * cross-runtime documentation primitives (`AuditCheck`, `CharterSection`,
 * `EditableField`, `EnvVar`, `ExitCode`, `Flag`, `SchemaSection`) live in
 * `@localpulse/api-contracts/docs` and are re-exported here for backward
 * compatibility with existing CLI/SPA imports of `@localpulse/cli/docs`.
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
