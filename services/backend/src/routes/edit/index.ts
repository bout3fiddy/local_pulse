/**
 * Entrypoint for the owner-edit route surface. Callers mount all edit
 * endpoints with a single helper.
 *
 * `registerEditRoutes(app)` mounts:
 *   - ownership listings (`/api/my-posters`, `/api/poster/{id}/can-edit`,
 *     `/api/poster/{id}/status`)
 *   - delete (`DELETE /api/poster/{id}`)
 *   - event PATCH (`PATCH /api/events/{id}`)
 *   - poster media CRUD (`POST/PUT/DELETE /api/poster/{id}/media[*]`)
 *   - entity CRUD (`/api/events/{id}/entities[*]`)
 *
 * The helper keeps the shared `PosterStorage` adapter wiring in one place
 * so tests can pass an in-memory fake.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../app/createApp";
import { registerDeleteRoute } from "./delete";
import { registerEntityRoutes } from "./entities";
import { registerEventPatchRoute } from "./event-patch";
import { registerMediaRoutes } from "./media";
import { registerOwnershipRoutes } from "./ownership";
import {
  defaultPosterStorage,
  type PosterStorage,
} from "../../services/edit/poster-storage";

export interface RegisterEditRoutesOptions {
  readonly storage?: PosterStorage;
}

export function registerEditRoutes(
  app: Hono<AppEnv>,
  opts: RegisterEditRoutesOptions = {},
): void {
  const storage = opts.storage ?? defaultPosterStorage();
  registerOwnershipRoutes(app);
  registerDeleteRoute(app, { storage });
  registerEventPatchRoute(app);
  registerMediaRoutes(app, { storage });
  registerEntityRoutes(app);
}

export { requirePosterOwner } from "./ownership";
