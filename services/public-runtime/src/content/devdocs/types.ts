/** Shared devdocs types. NavSectionId unions every tab's section ids. */

import { CHARTER_SECTIONS } from "@localpulse/cli/docs";

export type SnippetKey = "initialize" | "tools-list" | "search";
export type CodeLang = "bash" | "json" | "text" | "yaml";
export type DevDocsTab = "mcp" | "cli" | "charter";

/**
 * Divio documentation-system quadrants. Every nav item (other than group
 * headers) is tagged with one. Tutorial + How-to + Reference + Explanation,
 * per https://docs.divio.com/documentation-system/.
 */
export type QuadrantId = "tutorial" | "how-to" | "reference" | "explanation";

export const MCP_NAV_IDS = [
  // Tutorial
  "mcp-tutorial-first-search",
  // How-to
  "mcp-howto-filters",
  "mcp-howto-detail",
  "mcp-howto-paginate",
  // Reference
  "mcp-ref-transport",
  "mcp-ref-tools",
  "mcp-ref-limits",
  "mcp-ref-errors",
  // Explanation
  "mcp-explain-readonly",
  "mcp-explain-clients",
  "mcp-explain-scope",
] as const;

export const CLI_NAV_IDS = [
  // Tutorial
  "cli-tutorial-install",
  "cli-tutorial-agent",
  "cli-tutorial-manual",
  // How-to
  "cli-howto-pair-device",
  "cli-howto-pair-agent",
  "cli-howto-ci",
  "cli-howto-search",
  "cli-howto-config",
  "cli-howto-edit-published",
  "cli-howto-edit-draft",
  "cli-howto-lint",
  "cli-howto-resubmit",
  "cli-howto-delete",
  // Reference
  "cli-ref-commands",
  "cli-ref-global-flags",
  "cli-ref-exit-codes",
  "cli-ref-env-vars",
  "cli-ref-schema",
  "cli-ref-editable",
  "cli-ref-audit",
  // Explanation
  "cli-explain-self-describing",
  "cli-explain-drafts-vs-published",
  "cli-explain-audit-modes",
  "cli-explain-token",
  "cli-explain-auth-non-blocking",
] as const;

/** Root id of the CLI "All commands" section. */
export const CLI_REF_COMMANDS_ROOT_ID = "cli-ref-commands";
/** Prefix used by per-command sub-pages under Reference → All commands. */
export const CLI_REF_COMMAND_PREFIX = `${CLI_REF_COMMANDS_ROOT_ID}:`;

// Charter nav ids come straight from the `## <heading>` slugs parsed out of
// draft-quality.md. Using the same ids as the rendered h2 anchors lets the
// sidebar hash links scroll to each section without a translation layer.
export const CHARTER_NAV_IDS = CHARTER_SECTIONS.map((s) => s.id);

// Charter section ids are parsed from markdown at runtime, so we let
// NavSectionId accept any string while still hinting the MCP/CLI literals.
export type NavSectionId =
  | (typeof MCP_NAV_IDS)[number]
  | (typeof CLI_NAV_IDS)[number]
  | (string & {});

/**
 * Sidebar nav item. Two shapes:
 * - A section link (has `id`, `quadrant`). Rendered as a clickable list item.
 * - A group header (has `groupHeader: true`, `quadrant`). Rendered as a
 *   non-clickable section divider above its quadrant's links.
 */
export type NavItem =
  | {
      id: NavSectionId;
      label: string;
      quadrant: QuadrantId;
      groupHeader?: false;
      /**
       * When set, this item is a sub-page of another section (e.g. a single
       * command under `cli-ref-commands`). The mobile tab strip hides items
       * with a parent; the desktop sidebar indents them by `depth`.
       */
      parentId?: NavSectionId;
      /**
       * Sidebar indent level. `undefined` / `0` renders flush with quadrant
       * entries; `1`+ indents once per level (used by per-command sub-items
       * under `cli-ref-commands`).
       */
      depth?: number;
    }
  | {
      id: string;
      label: string;
      quadrant: QuadrantId;
      groupHeader: true;
    };

/** Divio quadrant metadata used for badges and sidebar group headers. */
export const QUADRANT_META: Record<QuadrantId, { label: string }> = {
  tutorial: { label: "Tutorial" },
  "how-to": { label: "How-to" },
  reference: { label: "Reference" },
  explanation: { label: "Explanation" },
};

/**
 * A single "How to X" recipe card — shared shape between MCP and CLI
 * how-to sections so the renderer is a single primitive.
 */
export type HowToRecipe = {
  id: NavSectionId;
  title: string;
  goal: string;
  code: string;
  verify?: string;
};

/** Type-guard splitting `NavItem` into section links vs group headers. */
export const isNavSectionLink = (
  item: NavItem,
): item is Extract<NavItem, { groupHeader?: false }> =>
  !("groupHeader" in item && item.groupHeader === true);
