/**
 * Registry of event status flags (cancelled / sold-out / postponed).
 *
 * Consumed by:
 *   - `EVENT_FIELD_REGISTRY` (wraps each flag as an `optionalBoolean`
 *     PATCH field with `kind: "scalar"` storage).
 *   - Frontend render components (`EventPageStatusFlagsRow`,
 *     `StatusFlagsEditor`) — migration scheduled for WP-12.
 *
 * Adding a flag here adds the PATCH field, the backend column write, the
 * docs row, and the renderable label with one edit.
 */

export type EventStatusFlagKey = "is_cancelled" | "is_sold_out" | "is_postponed";

export interface EventStatusFlag {
  readonly key: EventStatusFlagKey;
  readonly label: string;
  /** StatusBadge variant id — matches frontend component variants. */
  readonly variant: "cancelled" | "sold-out" | "postponed";
  /** Lower = higher priority in the renderable row. */
  readonly priority: number;
}

export const EVENT_STATUS_FLAGS: readonly EventStatusFlag[] = [
  { key: "is_cancelled", label: "Cancelled", variant: "cancelled", priority: 1 },
  { key: "is_sold_out", label: "Sold Out", variant: "sold-out", priority: 2 },
  { key: "is_postponed", label: "Postponed", variant: "postponed", priority: 3 },
];

export const EVENT_STATUS_FLAG_KEYS: readonly EventStatusFlagKey[] =
  EVENT_STATUS_FLAGS.map((flag) => flag.key);

export function getStatusFlagByKey(key: EventStatusFlagKey): EventStatusFlag {
  const flag = EVENT_STATUS_FLAGS.find((f) => f.key === key);
  if (!flag) throw new Error(`[status-flags] unknown flag key '${key}'`);
  return flag;
}
