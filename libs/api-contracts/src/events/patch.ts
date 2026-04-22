/**
 * `PATCH /api/events/{poster_id}` body — derived from
 * `EVENT_FIELD_REGISTRY`.
 *
 * Every nullable-optional field uses the three-way intent contract:
 *   - absent        → leave field unchanged
 *   - explicit null → clear field
 *   - value         → set to new value
 *
 * Status flags (`is_cancelled`, `is_sold_out`, `is_postponed`) are
 * two-way (`optional`, no explicit-null). Schema is `.strict()`: unknown
 * fields get a 400.
 *
 * See `EventPatchPayload` in `services/public-runtime/src/lib/api/events.ts`.
 *
 * ## Static type vs runtime shape
 *
 * `buildPatchSchema` produces a `z.ZodObject<Record<string, z.ZodTypeAny>>`
 * which loses per-field type information. Downstream frontend code reads
 * draft patch values as typed arrays/strings, so we assert the Zod
 * object into `EventPatchShape` below. The registry drift-regression
 * test (`field-registry.test.ts`) locks in that the runtime object's
 * shape matches the declared fields.
 */
import { z } from "zod";

import { nullableOptional } from "../shared/nullable";
import { EventDateRangeReadSchema } from "./detail";
import { EVENT_FIELD_REGISTRY, buildPatchSchema } from "./field-registry";

type NullableOpt<T extends z.ZodTypeAny> = ReturnType<typeof nullableOptional<T>>;

/**
 * Declared patch shape — must match what `buildPatchSchema(EVENT_FIELD_REGISTRY)`
 * produces. Checked by the regression test.
 */
export type EventPatchShape = {
  title: NullableOpt<z.ZodString>;
  venue_name: NullableOpt<z.ZodString>;
  event_datetime_ranges: NullableOpt<z.ZodArray<typeof EventDateRangeReadSchema>>;
  venue_city: NullableOpt<z.ZodString>;
  event_type: NullableOpt<z.ZodString>;
  tags: NullableOpt<z.ZodArray<z.ZodString>>;
  description: NullableOpt<z.ZodString>;
  description_paragraphs: NullableOpt<z.ZodArray<z.ZodString>>;
  performers: NullableOpt<z.ZodArray<z.ZodString>>;
  lineup_text: NullableOpt<z.ZodString>;
  pricing: NullableOpt<z.ZodRecord<z.ZodString, z.ZodUnknown>>;
  ticketing_url: NullableOpt<z.ZodString>;
  embed_urls: NullableOpt<
    z.ZodArray<
      z.ZodObject<{
        url: z.ZodString;
        platform: z.ZodString;
        context: z.ZodOptional<z.ZodString>;
      }>
    >
  >;
  is_cancelled: z.ZodOptional<z.ZodBoolean>;
  is_sold_out: z.ZodOptional<z.ZodBoolean>;
  is_postponed: z.ZodOptional<z.ZodBoolean>;
  event_datetime: NullableOpt<z.ZodString>;
  event_datetimes: NullableOpt<z.ZodArray<z.ZodString>>;
};

export const EventPatchSchema = buildPatchSchema(EVENT_FIELD_REGISTRY) as unknown as z.ZodObject<
  EventPatchShape,
  "strict"
>;

export type EventPatch = z.infer<typeof EventPatchSchema>;
