// Structural builders for `next_action` payloads. Pure data — the
// rendering side lives in `lib/render/next-action.ts`.

import type { NextAction } from "./types";

/** Shared `next_action` for every code whose remedy is "pair via device flow". */
export function authLoginNextAction(): NextAction {
  return {
    action: "fix_auth",
    command: "auth login --device",
  };
}
