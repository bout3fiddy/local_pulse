/**
 * Event repository constants.
 *
 * Cross-surface list/cache constants live in `@localpulse/api-contracts`
 * (`search/limits.ts`) and are re-exported here so local callers keep
 * their import paths without drifting from the contract.
 */

import {
  EVENTS_CACHE_MAX_AGE_SECONDS,
  EVENTS_CACHE_SWR_SECONDS,
  LIST_LIMIT_DEFAULT,
  LIST_LIMIT_MAX,
} from "@localpulse/api-contracts";

export const CONFIDENCE_THRESHOLD = 0.7;
export const POSTER_LOOKUP_LIMIT = 1;
export const MAX_ENTITIES_PER_EVENT = 200;
export const EVENT_SLUG_LOOKUP_LIMIT = 50;

export {
  EVENTS_CACHE_MAX_AGE_SECONDS,
  EVENTS_CACHE_SWR_SECONDS,
  LIST_LIMIT_DEFAULT,
  LIST_LIMIT_MAX,
};
