// Public barrel for the emit/ subsystem.
//
// External callers import from `../lib/emit` (the lib/emit.ts file used
// to live there); after the WP-07 follow-up split, the same path
// resolves to this barrel via Node's directory-index resolution.
//
// `remedies.ts` stays internal — only `classify.ts` consumes it. Adding
// a new export here is fine for new public API; do not re-export the
// remedies table itself, which is the CLI's mapping to backend codes
// and should not be a stable surface for callers.

export type {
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
  emitError,
  emitProgress,
  emitSchemaInvalid,
  emitWarning,
} from "./emitters";

export { classifyError } from "./classify";

export { authLoginNextAction, renderNextActionProse } from "./prose";
