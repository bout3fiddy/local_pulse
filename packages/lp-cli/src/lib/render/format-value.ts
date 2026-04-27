// Tiny render helpers shared by the events/edit and drafts/edit views.

export function truncate(value: string, max: number): string {
  return value.length > max ? `${value.slice(0, max - 3)}...` : value;
}

export function displayValue(value: unknown): string {
  return Array.isArray(value) || (typeof value === "object" && value !== null)
    ? JSON.stringify(value)
    : String(value);
}

export function pluralize(n: number, base: string): string {
  return `${n} ${base}${n === 1 ? "" : "s"}`;
}
