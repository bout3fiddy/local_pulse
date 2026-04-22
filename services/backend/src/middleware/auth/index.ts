/**
 * Auth middleware — public barrel.
 *
 * The 21-consumer import path `../middleware/auth` resolves here via
 * Node's `index.ts` lookup, so internal refactors (splitting
 * `resolve.ts` further, adding new providers) don't ripple through
 * every consumer.
 *
 * - Parses `Authorization: Bearer <token>`.
 * - Dispatches on prefix: `lp_cli_*` / `lp_mcp_*` → CLI-token verifier;
 *   otherwise → Hanko JWT verifier.
 * - Attaches `c.set('user', { email, internalUserId, source })` on success.
 * - Honors LOCAL_MODE auth bypass (see `src/auth/bypass.ts`).
 *
 * `authRequired` short-circuits with 401 on failure; `authOptional`
 * proceeds with `user = null`.
 */

export { authRequired, authOptional } from "./middleware";
export { requireJwtUser } from "./resolve";
export type {
  AuthContextVars,
  AuthenticatedUser,
  AuthSource,
} from "./resolve";
