# DECISIONS — `@localpulse/api-contracts`

This package exists because three copies of the same types drifted apart:
Python Pydantic models (backend), TS interfaces (frontend), and a third TS
copy (CLI). The port to TypeScript consolidates the three into a single Zod
source of truth, and we close the five known drifts in the process.

Each entry below records the resolution, the rationale, and the call sites
that must follow.

---

## DRIFT #1 — `EventsQuery` pagination mode

**Symptom.** Backend (`event_query_repository.py`) uses opaque
cursor-based pagination (`cursor` + `has_more` / `next_cursor`). The
existing frontend `EventsQuery` type declares `offset`. The CLI read
surface (`cli_read_routes.py`) also uses cursor (integer) pagination.

**Resolution.** Cursor-based is the source of truth.
`EventsQuerySchema` in `src/events/query.ts` exposes `cursor: CursorSchema`
and no `offset`. WP-05 migrates the frontend call sites
(`services/public-runtime/src/lib/api/events.ts`,
`src/pages/landing/useLandingSearch.ts`) from offset arithmetic to cursor
passthrough.

**Why.** The backend cannot cheaply translate offset → cursor without
re-running the query plan, and the offset path currently only works
because the frontend list endpoints cap at 100 events. Switching the
contract now prevents the port from carrying a known-broken shape.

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

## DRIFT #5 — `UserProfile.likes_count` optionality

**Symptom.** Backend always emits `likes_count: int`. The frontend
`UserProfile` interface marked it optional (`likes_count: number`) and
some call sites guarded against `undefined`.

**Resolution.** Required `number` (`z.number().int().min(0)`).

**Why.** Frontend defensive guards mask backend regressions. With the
field required, a missing `likes_count` becomes a loud Zod parse failure
instead of a silent `0` on the profile page.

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
