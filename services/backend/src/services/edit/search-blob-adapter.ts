/**
 * Route-local adapter wrapping the pure search-blob helpers with DB
 * binding generation. The route handler passes in the parameter-index
 * state and gets back the `search_blob = ...` SQL fragment + the new
 * params to append to the UPDATE.
 *
 * Splitting this out keeps `routes/edit/event-patch.ts` focused on
 * request parsing and response shaping.
 */

import {
  applyPatches,
  buildPatches,
  DEFAULT_BLOB_STR_MAPPING,
  parseSearchBlob,
  rebuildFullText,
  type SearchBlob,
  type SearchBlobPatchOp,
} from "../shared/search-blob/pure";

export interface BuildSearchBlobUpdateArgs {
  /** Current blob as read from the DB (may be null for pristine rows). */
  readonly currentBlob: SearchBlob | null;
  /** Partial patch body — only fields present are applied. */
  readonly partial: Record<string, unknown>;
  /** Optional overrides for the default string-blob key mapping. */
  readonly blobStrMapping?: Readonly<Record<string, string>>;
  /** Starting parameter index ($N) the caller is using for this statement. */
  readonly startIndex: number;
}

export interface SearchBlobUpdatePlan {
  /** New in-memory blob (caller can pass to embedding recompute). */
  readonly nextBlob: SearchBlob;
  /** SQL expression for the assignment, e.g. `search_blob = jsonb_set(...)`. */
  readonly sqlFragment: string;
  /** Positional parameter values to append to the UPDATE's binding array. */
  readonly params: unknown[];
  /** The `$N` index the next SET clause should start at. */
  readonly nextIndex: number;
  /** Whether any patches were produced (useful to branch on). */
  readonly hasPatches: boolean;
}

/**
 * Build the `search_blob = jsonb_set(jsonb_set(..., k1, v1), k2, v2, ...)`
 * fragment plus the new parameter list the caller should extend.
 *
 * The algorithm uses a leading `COALESCE(search_blob, '{}'::jsonb)`,
 * chained `jsonb_set` calls (`(array, value)` pairs as `$N`/`$N+1`),
 * and a final `full_text` op built from the merged in-memory blob.
 */
export function buildSearchBlobUpdate(
  args: BuildSearchBlobUpdateArgs,
): SearchBlobUpdatePlan {
  const ops: SearchBlobPatchOp[] = buildPatches(
    args.partial,
    args.blobStrMapping ?? DEFAULT_BLOB_STR_MAPPING,
  );
  if (ops.length === 0) {
    return {
      nextBlob: args.currentBlob ?? {},
      sqlFragment: "",
      params: [],
      nextIndex: args.startIndex,
      hasPatches: false,
    };
  }

  const merged = applyPatches(args.currentBlob ?? {}, ops);
  // `applyPatches` already rebuilds full_text — add an explicit final
  // `full_text` JSON op so the UPDATE sets it alongside the rest.
  const opsWithFullText: SearchBlobPatchOp[] = [
    ...ops,
    { key: "full_text", jsonValue: JSON.stringify(rebuildFullText(merged)) },
  ];

  // GUARDRAIL: `op.jsonValue` is a pre-serialized JSON string (e.g. `"foo"`
  // for the title key). `postgres.js` auto-JSON-encodes any JS string bound
  // to a jsonb-typed parameter, so `$N::jsonb` would double-encode it into
  // a jsonb scalar string. Forcing the param through text with
  // `($N::text)::jsonb` sends it as TEXT and lets Postgres parse it once.
  let expr = "COALESCE(search_blob, '{}'::jsonb)";
  const params: unknown[] = [];
  let pidx = args.startIndex;
  for (const op of opsWithFullText) {
    expr = `jsonb_set(${expr}, $${pidx}, ($${pidx + 1}::text)::jsonb)`;
    params.push([op.key]); // Postgres text[] — single-key path.
    params.push(op.jsonValue);
    pidx += 2;
  }

  return {
    nextBlob: merged,
    sqlFragment: `search_blob = ${expr}`,
    params,
    nextIndex: pidx,
    hasPatches: true,
  };
}

export { parseSearchBlob };
