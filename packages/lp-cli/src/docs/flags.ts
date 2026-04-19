/**
 * Re-export shim — flag/exit-code/env-var constants live in
 * `@localpulse/api-contracts/docs` so the backend can render them in the
 * `/.well-known/localpulse/cli-reference` and skill bodies without depending
 * on the CLI package.
 */
export {
  EXIT_CODES,
  GLOBAL_FLAGS,
  ENV_VARS,
} from "@localpulse/api-contracts/docs";
