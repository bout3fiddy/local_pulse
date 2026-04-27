// Tiny render helpers shared across views.

// Strip ASCII control chars (incl. ESC 0x1B used by ANSI / OSC sequences)
// from server-sourced strings before they reach the terminal. CWE-150:
// without this, a malicious event title / venue / URL could move the
// cursor, forge hyperlinks, or trigger OSC 52 clipboard injection when
// a maintainer runs `events search` / `drafts list`. Tab (0x09), LF
// (0x0A), and CR (0x0D) survive as benign whitespace.
const TERMINAL_CONTROL_RE = /[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]/g;

export function safeText(input: string): string {
  return input.replace(TERMINAL_CONTROL_RE, "");
}

export function truncate(value: string, max: number): string {
  return value.length > max ? `${value.slice(0, max - 3)}...` : value;
}

export function displayValue(value: unknown): string {
  // JSON.stringify escapes control chars (`\x1b` → ``) so its
  // output is always terminal-safe; safeText wraps the String(...)
  // branch for primitives that could still contain raw bytes.
  return Array.isArray(value) || (typeof value === "object" && value !== null)
    ? JSON.stringify(value)
    : safeText(String(value));
}

export function pluralize(n: number, base: string): string {
  return `${n} ${base}${n === 1 ? "" : "s"}`;
}
