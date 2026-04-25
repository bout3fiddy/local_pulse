import type { CharterSection } from "./types";

/**
 * Editorial charter metadata. The raw markdown lives at
 * `libs/api-contracts/src/docs/draft-quality.md` and is the single source of
 * truth for the CLI's `drafts guide`, the `/dev` Charter section, and the
 * backend's `/.well-known/localpulse/charter.md` endpoint.
 *
 * Bun and Vite load text assets with different import syntaxes, so this file
 * stays free of text-import syntax. Each runtime owns its own loader:
 *   - Bun (CLI + backend): `./charter-text.ts` (uses `with { type: "text" }`)
 *   - Vite (frontend): `@localpulse/api-contracts/docs/draft-quality.md?raw`
 *
 * `CHARTER_SECTIONS` and the pure `extractCharterSectionFrom()` helper take
 * raw markdown as input — they don't load it themselves.
 */

/**
 * Ordered list of `## <heading>` sections in `draft-quality.md`. Must stay in
 * sync with the actual headings; CLI tests cross-check by calling
 * `extractCharterSectionFrom(CHARTER_MD, id)` for each id.
 */
export const CHARTER_SECTIONS: CharterSection[] = [
  { id: "architecture", label: "architecture" },
  { id: "venue", label: "venue" },
  { id: "specificity", label: "specificity" },
  { id: "paragraphs", label: "paragraphs" },
  { id: "description", label: "description" },
  { id: "rhythm", label: "rhythm" },
  { id: "mining", label: "mining" },
  { id: "voice", label: "voice" },
  { id: "entities", label: "entities" },
  { id: "embeds", label: "embeds" },
  { id: "performers", label: "performers" },
  { id: "lineup", label: "lineup" },
  { id: "tags", label: "tags" },
  { id: "pricing", label: "pricing" },
  { id: "translation", label: "translation" },
  { id: "integrity", label: "integrity" },
  { id: "poster-media", label: "poster-media" },
  { id: "workflow", label: "workflow" },
];

export function extractCharterSectionFrom(markdown: string, name: string): string | null {
  const normalized = name.trim().toLowerCase();
  const lines = markdown.split("\n");
  let start = -1;
  let end = lines.length;
  for (let i = 0; i < lines.length; i += 1) {
    const match = /^##\s+(.+?)\s*$/.exec(lines[i] ?? "");
    if (!match) continue;
    const heading = match[1]!.trim().toLowerCase();
    if (start === -1) {
      if (heading === normalized) start = i;
    } else {
      end = i;
      break;
    }
  }
  if (start === -1) return null;
  return lines.slice(start, end).join("\n").trimEnd() + "\n";
}

export function parseCharterHeadings(markdown: string): CharterSection[] {
  const sections: CharterSection[] = [];
  for (const line of markdown.split("\n")) {
    const match = /^##\s+(.+?)\s*$/.exec(line);
    if (!match) continue;
    const label = match[1]!.trim();
    sections.push({ id: label.toLowerCase(), label });
  }
  return sections;
}
