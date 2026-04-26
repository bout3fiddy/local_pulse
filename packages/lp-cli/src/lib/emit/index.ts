// Public barrel for the emit/ subsystem. External callers import from
// `../lib/emit`; this barrel resolves via Node's directory-index lookup.
//
// `remedies.ts` stays internal — only `classify.ts` consumes it. The
// remedy table is the CLI's mapping to backend codes and should not
// become a stable public surface.

export type {
  DryRunTarget,
  EmitErrorOptions,
  Envelope,
  FailureCode,
  FailureEnvelope,
  NextAction,
  SuccessCode,
  SuccessEnvelope,
} from "./types";
export { FAILURE_CODES } from "./types";

export { AuthFormatError, DevicePairingError } from "./errors";

export {
  buildDryRunEnvelope,
  emitError,
  emitProgress,
  emitSchemaInvalid,
  emitWarning,
} from "./emitters";

export { classifyError } from "./classify";

export { authLoginNextAction, renderNextActionProse } from "./prose";
