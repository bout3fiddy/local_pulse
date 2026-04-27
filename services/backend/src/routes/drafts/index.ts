/**
 * Drafts router entrypoint — mounts CRUD, media, retry, and publish
 * behind a single registration call from `createApp`.
 */

import type { Hono } from "hono";
import type { Sql } from "postgres";

import type { AppEnv } from "../../app/createApp";
import { getSettings } from "../../config/env";
import { getPool } from "../../db/pool";
import type { AsyncStorageClient } from "../../storage/async";
import { createAsyncR2Client } from "../../storage/async-s3";
import { registerDraftCrudRoutes, type DraftsRouteDeps } from "./crud";
import { registerDraftLifecycleRoutes } from "./lifecycle";
import { registerDraftMediaRoutes } from "./media";
import { registerPublishRoute } from "./publish";

export interface RegisterDraftRoutesOptions {
  readonly sql?: Sql;
  readonly storage?: AsyncStorageClient;
  readonly draftsBucket?: string;
}

/**
 * Mount every draft endpoint (CRUD + media + retry + publish) on the
 * supplied app. `opts` lets tests inject a stubbed `sql` / `storage`;
 * production wiring calls this with no options so the defaults
 * (`getPool()` + `createAsyncR2Client()`) kick in.
 */
export function registerDraftRoutes(
  app: Hono<AppEnv>,
  opts: RegisterDraftRoutesOptions = {},
): void {
  const settings = getSettings();
  const deps: DraftsRouteDeps = {
    sql: opts.sql ?? getPool(),
    storage: opts.storage ?? createAsyncR2Client(),
    draftsBucket: opts.draftsBucket ?? settings.media.draftsBucketName,
  };

  registerDraftCrudRoutes(app, deps);
  registerDraftMediaRoutes(app, deps);
  registerDraftLifecycleRoutes(app, deps);
  registerPublishRoute(app, { storage: deps.storage });
}

export type { DraftsRouteDeps } from "./crud";
