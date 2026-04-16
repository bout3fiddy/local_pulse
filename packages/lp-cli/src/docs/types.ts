export type ArgSpec = {
  name: string;
  required?: boolean;
  description: string;
  stdin?: boolean;
};

export type Flag = {
  name: string;
  value?: string;
  description: string;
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

export type EditableField = {
  field: string;
  type: string;
  constraint: string;
};
