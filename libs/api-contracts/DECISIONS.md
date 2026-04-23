# DECISIONS — `@localpulse/api-contracts`

This package exists because three copies of the same types drifted apart:
Python Pydantic models (backend), TS interfaces (frontend), and a third TS
copy (CLI). The port to TypeScript consolidates the three into a single Zod
source of truth, and we close the five known drifts in the process.

Each entry below records the resolution, the rationale, and the call sites
that must follow.

---

## DRIFT #1 — `EventsQuery` pagination mode [RESOLVED, WP-06]

**Symptom.** Backend (`event_query_repository.py`) used opaque
cursor-based pagination (`cursor` + `has_more` / `next_cursor`). The
existing frontend `EventsQuery` type declared `offset`. The CLI read
surface also used cursor (integer) pagination.

**Resolution.** Cursor-only on the public read surface.
`EventsQuerySchema` in `src/events/query.ts` exposes `cursor: CursorSchema`
and **no** `offset`. WP-06 removed the backend `offset` handler path on
`GET /api/events` — malformed/unknown `offset` now returns 422. Frontend
callers were already cursor-clean; no frontend code references offset on
the events list endpoint.

**Why.** The backend cannot cheaply translate offset → cursor without
re-running the query plan. Carrying both modes forced every
strictly-validating endpoint to keep an `offset` key as accepted-but-unused,
which turned 422 rejections into silent defaults. Dropping `offset`
entirely closes the drift.

---

## DRIFT #2 — `Event.event_type` nullability

**Symptom.** Python `public_runtime/models.py:Event.event_type` is
`str | None = None`; the frontend interface declares it as an optional
(`event_type?: string | null`). Some callers treated the field as
"required on read, optional on write".

**Resolution.** Required-nullable on both sides: the read shape
(`EventSchema`, `EventSummarySchema`) always emits the key, `null` when
absent. The write shape (`EventDraftDataSchema.event_type`) is
optional-nullable — see DRIFT #3.

**Why.** Predictability: every downstream renderer can destructure
`event.event_type` and branch on `null` without also checking `undefined`.

---

## DRIFT #3 — `EventDraftData.event_type` shape

**Symptom.** The draft writer shape had three variants in practice:
absent, empty-string, and explicit-null. Pydantic normalized `""` to
`None`; the TS side did not.

**Resolution.** Optional-nullable (two values: missing or explicit null).
The Zod schema runs the same normalize-to-null-on-empty transform as the
Pydantic `_normalize_event_type` validator, so callers who pass `""`
still end up with `null`.

**Why.** One canonical shape with one normalization point. No three-way
state means no "is this string already cleaned?" branches at call sites.

---

## DRIFT #4 — `time_intent` enum width

**Symptom.** Frontend `SearchEventsRequest` accepts
`"today" | "weekend"`. CLI route (`cli_read_routes.py`) accepts
`"today" | "weekend" | "upcoming"`. MCP tools (`mcp/tools/schemas.py`)
accept `"today" | "weekend"`.

**Resolution.**
- `TIME_INTENT_VALUES` (the union exported from `events/query.ts`)
  uses the CLI superset `'today' | 'weekend' | 'upcoming'`. Frontend
  call sites adopt the wider enum.
- MCP tool args keep the narrower pair for now — the MCP surface is
  read-only and tightly audited; adding `"upcoming"` there is out of
  scope for this WP.

**Why.** The backend already serves the wider enum on the CLI route;
there is no technical barrier to the frontend using it. The narrower
MCP enum stays narrow until an MCP product decision broadens it.

---

## DRIFT #6 — `entity_id` wire type [RESOLVED, WP-10]

**Symptom.** Three different declarations of the same column:
- `EntitySchema.entity_id` (`events/detail.ts`) — `union([string, number])`
  with a stale comment claiming entries could be UUID strings.
- `EditableEntitySchema.entity_id` (`cli/editable.ts`) — `number().int()`.
- `EntityCreateResponseSchema.entity_id` (`entities/entity.ts`) —
  `number().int().nullable()`.

**Resolution.** Canonical type is `z.number().int()`. Every read shape
agrees. `EntityCreateResponseSchema` keeps `.nullable()` because the
backend's `upsertEntity` declares `Promise<number | null>` and the route
forwards that null through on the wire.

**Why.** The `entities` table was rebuilt as `entity_id SERIAL PRIMARY
KEY` in migration `20260410120000_create_entities_user_supplied.sql`;
no production row carries a string id. The looser
`union([string, number])` was a stale tolerance from the dropped older
schema (`20260406120000_drop_entity_tables.sql`).

---

## DRIFT #7 — `pricing` wire shape [RESOLVED, WP-10]

**Symptom.** Four parallel pricing declarations:
- `PricingSchema` (`shared/pricing.ts`) — strict, `{free, amount, currency}`.
- `DraftPricingSchema` (`drafts/event-draft-data.ts`) — strict, same fields,
  `free.optional()` instead of `.default(false)`.
- `PricingSummarySchema` (`shared/pricing.ts`) — passthrough, adds
  `min`/`max`, no derivation from the canonical shape.
- `EventPatchSchema.pricing` (registry entry) — `z.record(string, unknown)`.
- `EditableEventFieldsSchema.pricing` — `z.record(string, unknown).nullable()`.

**Resolution.** Single base shape (`PRICING_BASE_SHAPE`) in
`shared/pricing.ts` drives:
- `PricingSchema` — strict object, every field optional. Used for draft
  `pricing` and PATCH `pricing` (via the registry entry).
- `PricingSummarySchema` — extends the base with `min`/`max` and
  `.passthrough()` for read paths (`EventSummary`, CLI editable read).
`DraftPricingSchema` is removed; draft uses `PricingSchema` directly.

**Why.** PATCH was silently writing junk to the `pricing` jsonb because
`z.record(string, unknown)` accepted any keys. With `PricingSchema`
strict-but-all-optional, unknown keys raise 400 at the boundary; valid
PATCH payloads (`{}`, `{free}`, `{amount, currency}`, clear via `null`)
all still pass. Read shapes stay tolerant via `.passthrough()` so
historical rows continue to deserialize.

---

## DECISION — `is_rejected` is orthogonal to `DRAFT_STATUSES` [WP-11]

**Context.** `EventSummarySchema` carries `is_rejected: boolean`,
`rejection_reason`, `rejection_details`. `PosterStatusSchema` also carries
`is_rejected`. `DRAFT_STATUSES` (`drafts/draft.ts`) lists
`["uploading", "processing", "ready", "failed"]` — no `"rejected"` value.
On its face this looks like enum drift: a status booleans imply but the
enum doesn't.

**Decision.** Keep both as-is. `DRAFT_STATUSES` is the **draft lifecycle**
(pre-publish), set by `services/backend/src/services/drafts/*`.
`is_rejected` is the **post-publish moderation** flag, derived in
`services/backend/src/services/events/read-service.ts:385` from a safety
check (`isSafe === null ? false : !isSafe`). They live on different rows
and represent orthogonal axes; collapsing them would lose information.

**Why.** A draft can succeed (status `ready` → published) and still be
flagged as `is_rejected` later by moderation. A draft can also fail
during processing (`status: failed`) without ever being rejected. Adding
`"rejected"` to the draft enum would conflate the two clocks.

---

## DRIFT #5 — `UserProfile.likes_count` optionality

**Symptom.** Backend always emits `likes_count: int`. The frontend
`UserProfile` interface marked it optional (`likes_count: number`) and
some call sites guarded against `undefined`.

**Resolution.** Required `number` (`z.number().int().min(0)`).

**Why.** Frontend defensive guards mask backend regressions. With the
field required, a missing `likes_count` becomes a loud Zod parse failure
instead of a silent `0` on the profile page.

---

---

## DECISION — cursor wire type split [WP-06]

**Context.** Each read surface wants a pagination cursor, but the
three surfaces disagree on the wire type:

- REST (`GET /api/events`, `POST /api/events/search`) — opaque
  `CursorSchema` (base64url string, 1–2048 chars).
- CLI (`GET /api/cli/events/search`) — same opaque string in schema;
  currently the backend still passes a bounded non-negative int through
  the route parsing because the legacy behavior exposed windowed
  pagination. Contract keeps string cursors; historical int cursors
  stay inside `routes/cli/events-search.ts` as implementation detail.
- MCP (`localpulse.search.events`) — bounded int `0..200`.

**Decision.** Keep the surface-specific cursor wire types. REST and CLI
use the opaque `CursorSchema` (base64url string); MCP keeps its
bounded int. Each surface's schema encodes the format it accepts;
there is no implicit conversion at the boundary.

**Why.** MCP wire schemas are pinned independently of the rest of the
system — agents that hard-code the current dotted tool names also
hard-code the integer cursor contract. Rewriting the MCP cursor as
base64url would break those agents for no gain; the int cursor keeps
the MCP side cheap to document and validate in JSON Schema form.
Conversely, the opaque REST cursor hides whatever the backend
happens to use (currently offset, tomorrow perhaps a keyset
checkpoint) so REST can evolve without a wire break.

---

## Non-drift design notes

### Datetimes reject `Z`

`DateTimeAmsterdam` is the canonical strict writer datetime: ISO-8601
with an explicit `±HH:MM` offset, no `Z`, no naive. Event render paths
use the offset from the string to derive venue-local time without
re-looking up `Europe/Amsterdam`; a `Z` input would silently shift day
boundaries for SEO canonicals and the "today" window.

Every writer schema reuses this rule: `DateRangeSchema` (draft
event_datetime_ranges in `drafts/event-draft-data.ts`) binds its `start`
and `stop` to `DateTimeAmsterdam` directly — no parallel definition.

The read side is deliberately looser. `EventDateTimeRead` (same module
as the writer) accepts the writer output OR any legacy string shape, so
rows persisted before WP-04 (which may be `Z` or naive) still
deserialize. `EventDateRangeReadSchema` derives its fields from
`EventDateTimeRead` — the writer/reader agreement is asserted by the
`datetime.test.ts` round-trip suite ("read schema accepts writer output
verbatim"). A future migration can tighten the read side once the
historical rows are backfilled with offsets.

### Entity vocabulary stays free-form

`entity_type` is `z.string()`, never an enum. `AGENTS.md` rule: any
suggestion map, allowlist, or pattern-match on `entity_type` values is a
bug. Validation stays structural (length, required) and never semantic.

### PATCH null-vs-missing

Every PATCH schema uses `nullableOptional` so `{field: null}` (clear)
differs from `{}` (no-op) differs from `{field: "value"}` (set). This
mirrors the Pydantic `Field(default=None)` + `exclude_unset=True` behavior
on the Python side.
