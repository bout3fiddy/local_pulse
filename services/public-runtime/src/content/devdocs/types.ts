/** Shared devdocs types. NavSectionId unions every tab's section ids. */

import { CHARTER_SECTIONS } from "@localpulse/cli/docs";

export type SnippetKey = "initialize" | "tools-list" | "search";
export type CodeLang = "bash" | "json" | "text" | "yaml";
export type DevDocsTab = "mcp" | "cli" | "charter";

export const MCP_NAV_IDS = [
  "overview",
  "quickstart",
  "tools",
  "workflows",
  "faq",
] as const;

export const CLI_NAV_IDS = [
  "cli-install",
  "cli-auth",
  "cli-drafts",
  "cli-drafts-guide",
  "cli-drafts-lint",
  "cli-drafts-delete",
  "cli-publish",
  "cli-search",
  "cli-edit",
  "cli-config",
] as const;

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

export type NavItem = { id: NavSectionId; label: string };
