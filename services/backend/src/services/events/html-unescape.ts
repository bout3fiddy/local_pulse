/**
 * `html.unescape` port for title / description / performer strings.
 *
 * Python's `html.unescape` decodes the five XML entities plus named and
 * numeric character references. We mirror the behavior for strings that
 * arrive in the search_blob — enrichment sometimes stores `&amp;` etc.
 *
 * Implementation: decode the five XML entities + numeric `&#NNN;` /
 * `&#xNN;` plus a small whitelist of named entities actually observed in
 * production search blobs. Anything else is passed through unchanged.
 */

const NAMED_ENTITIES: Readonly<Record<string, string>> = {
  amp: "&",
  lt: "<",
  gt: ">",
  quot: '"',
  apos: "'",
  nbsp: "\u00a0",
  rsquo: "\u2019",
  lsquo: "\u2018",
  rdquo: "\u201d",
  ldquo: "\u201c",
  ndash: "\u2013",
  mdash: "\u2014",
  hellip: "\u2026",
  euro: "\u20ac",
  copy: "\u00a9",
  reg: "\u00ae",
  trade: "\u2122",
  middot: "\u00b7",
  bull: "\u2022",
  laquo: "\u00ab",
  raquo: "\u00bb",
};

const ENTITY_RE = /&(#(?:x([0-9a-f]+)|(\d+))|([a-z][a-z0-9]*));/gi;

export function htmlUnescape(input: string): string {
  if (!input.includes("&")) return input;
  return input.replace(
    ENTITY_RE,
    (match, _full, hex: string | undefined, dec: string | undefined, name: string | undefined) => {
      if (hex) {
        const code = Number.parseInt(hex, 16);
        if (Number.isFinite(code)) return String.fromCodePoint(code);
        return match;
      }
      if (dec) {
        const code = Number.parseInt(dec, 10);
        if (Number.isFinite(code)) return String.fromCodePoint(code);
        return match;
      }
      if (name) {
        const replacement = NAMED_ENTITIES[name.toLowerCase()];
        return replacement ?? match;
      }
      return match;
    },
  );
}
