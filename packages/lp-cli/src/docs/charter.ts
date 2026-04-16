import type { CharterSection } from "./types";

/**
 * Editorial charter data. The raw markdown lives at
 * `packages/lp-cli/src/guides/draft-quality.md` and is the single source of
 * truth for both `localpulse drafts guide` and the `/dev` Charter section.
 *
 * Bun and Vite load text assets with different import syntaxes, so neither
 * this file nor the shared metadata module imports the markdown directly.
 * Instead, each runtime owns its own loader:
 *   - CLI (Bun): `src/docs/charter-text.ts` (uses `with { type: "text" }`)
 *   - Frontend (Vite): `services/public-runtime/src/content/devdocs/cliContent.ts`
 *     (uses `@localpulse/cli/guides/draft-quality.md?raw`)
 *
 * The `CHARTER_SECTIONS` export and the pure `extractCharterSectionFrom()`
 * helper are derived from whatever raw markdown a consumer hands in.
 */

/**
 * Ordered list of `## <heading>` sections in `draft-quality.md`. Must stay in
 * sync with the actual headings; `commands.test.ts` cross-checks by calling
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
