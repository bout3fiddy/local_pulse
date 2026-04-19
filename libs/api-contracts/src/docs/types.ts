/**
 * Cross-runtime documentation primitives — shapes shared between the CLI's
 * help/charter machinery, the public-runtime devdocs page, and the backend's
 * agent-discovery surfaces under `/.well-known/`. Pure types; no runtime code.
 *
 * CLI-specific shapes (`ArgSpec`, `Command`, `Example`, `Mode`) stay in
 * `packages/lp-cli/src/docs/types.ts` because they describe the CLI's
 * subcommand structure and are not consumed by the backend.
 */

export type Flag = {
  name: string;
  value?: string;
  description: string;
};

export type SchemaSection = {
  name: string;
  fields: string[];
};

export type AuditCheck = {
  section: string;
  required: string;
  checks: string;
};

export type ExitCode = {
  code: string;
  meaning: string;
};

export type EnvVar = {
  name: string;
  description: string;
};

export type CharterSection = {
  id: string;
  label: string;
};

export type EditableField = {
  field: string;
  type: string;
  constraint: string;
};
