/**
 * `PATCH /api/events/{poster_id}` body — derived from
 * `EVENT_FIELD_REGISTRY`.
 *
 * Nullable-optional fields encode three-way intent (absent / null / value);
 * status flags are two-way (absent / value). `.strict()` rejects unknown
 * fields with a 400.
 *
 * `EventPatchShape` is the hand-typed surface consumers rely on —
 * `buildPatchSchema` erases per-field types, so the assertion below
 * preserves them. The drift-regression test locks runtime and static
 * shapes in sync.
 */
import { z } from "zod";

import { nullableOptional } from "../shared/nullable";
import { PricingSchema } from "../shared/pricing";
import { EventDateRangeReadSchema } from "./detail";
import { CountryCodeSchema, EVENT_FIELD_REGISTRY, buildPatchSchema } from "./field-registry";

type NullableOpt<T extends z.ZodTypeAny> = ReturnType<typeof nullableOptional<T>>;

export type EventPatchShape = {
  title: NullableOpt<z.ZodString>;
  venue_name: NullableOpt<z.ZodString>;
  event_datetime_ranges: NullableOpt<z.ZodArray<typeof EventDateRangeReadSchema>>;
  venue_city: NullableOpt<z.ZodString>;
  venue_country: NullableOpt<typeof CountryCodeSchema>;
  event_type: NullableOpt<z.ZodString>;
  tags: NullableOpt<z.ZodArray<z.ZodString>>;
  description: NullableOpt<z.ZodString>;
  description_paragraphs: NullableOpt<z.ZodArray<z.ZodString>>;
  performers: NullableOpt<z.ZodArray<z.ZodString>>;
  lineup_text: NullableOpt<z.ZodString>;
  pricing: NullableOpt<typeof PricingSchema>;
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
  start_time_unknown: z.ZodOptional<z.ZodBoolean>;
  event_datetime: NullableOpt<z.ZodString>;
  event_datetimes: NullableOpt<z.ZodArray<z.ZodString>>;
};

export const EventPatchSchema = buildPatchSchema(EVENT_FIELD_REGISTRY) as unknown as z.ZodObject<
  EventPatchShape,
  "strict"
>;

export type EventPatch = z.infer<typeof EventPatchSchema>;
