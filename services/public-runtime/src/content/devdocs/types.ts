/** Shared devdocs types. NavSectionId unions every tab's section ids. */

export type CodeLang = "bash" | "json" | "text" | "yaml";
export type DevDocsTab = "mcp" | "cli";
export type QuadrantId = "tutorial" | "how-to" | "reference" | "explanation";

export const MCP_NAV_IDS = [
  // Tutorial
  "mcp-tutorial-first-query",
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
  "mcp-explain-feeds",
] as const;

export const CLI_NAV_IDS = [
  // Tutorial
  "cli-tutorial-install",
  // How-to
  "cli-howto-cities",
  "cli-howto-list",
  "cli-howto-show",
  "cli-howto-config",
  // Reference
  "cli-ref-commands",
  "cli-ref-global-flags",
  "cli-ref-exit-codes",
  "cli-ref-env-vars",
  // Explanation
  "cli-explain-readonly",
] as const;

export const CLI_REF_COMMANDS_ROOT_ID = "cli-ref-commands";
export const CLI_REF_COMMAND_PREFIX = `${CLI_REF_COMMANDS_ROOT_ID}:`;

export type NavSectionId =
  | (typeof MCP_NAV_IDS)[number]
  | (typeof CLI_NAV_IDS)[number]
  | (string & {});

export type NavItem =
  | {
      id: NavSectionId;
      label: string;
      quadrant: QuadrantId;
      groupHeader?: false;
      parentId?: NavSectionId;
      depth?: number;
    }
  | {
      id: string;
      label: string;
      quadrant: QuadrantId;
      groupHeader: true;
    };

export const QUADRANT_META: Record<QuadrantId, { label: string }> = {
  tutorial: { label: "Tutorial" },
  "how-to": { label: "How-to" },
  reference: { label: "Reference" },
  explanation: { label: "Explanation" },
};

export type HowToRecipe = {
  id: NavSectionId;
  title: string;
  goal: string;
  code: string;
  verify?: string;
};

export const isNavSectionLink = (
  item: NavItem,
): item is Extract<NavItem, { groupHeader?: false }> =>
  !("groupHeader" in item && item.groupHeader === true);
