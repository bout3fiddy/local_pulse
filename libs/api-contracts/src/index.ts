/**
 * @localpulse/api-contracts — public barrel.
 *
 * Every cross-service shape (backend ↔ frontend ↔ CLI) lives here.
 * Import from subpaths when a caller needs only one slice (e.g.
 * `@localpulse/api-contracts/src/mcp/tools`); most consumers just import
 * from the package root.
 */

// Shared primitives
export * from "./shared/datetime";
export * from "./shared/nullable";
export * from "./shared/pagination";
export * from "./shared/pricing";
export * from "./shared/tags";

// Search registries (TIME_INTENTS + cross-surface limits/cache constants)
export * from "./search/intents";
export * from "./search/limits";

// Slug + URL grammar
export * from "./slugs";

// SEO-shared constants (LCP preload sizes)
export * from "./seo";

// Locale data
export * from "./data/locale";

// Events
export * from "./events/summary";
export * from "./events/detail";
export * from "./events/event-page-document";
export * from "./events/query";
export * from "./events/patch";
export * from "./events/batch";
export * from "./events/city-counts";
export * from "./events/field-registry";
export * from "./events/status-flags";
export * from "./events/entity-to-schema-org";

// REST endpoint paths
export * from "./paths";

// Embeds
export * from "./embeds";

// Drafts
export * from "./drafts/event-draft-data";
export * from "./drafts/event-input";
export * from "./drafts/validate";
export * from "./drafts/draft";
export * from "./drafts/media";
export * from "./drafts/publish";

// Entities
export * from "./entities/entity";

// Media
export * from "./media/poster-media";
export * from "./media/upload-policy";

// Likes
export * from "./likes/like";

// Users
export * from "./users/profile";
export * from "./users/avatar";
export * from "./users/onboarding";

// Venues
export * from "./venues/autocomplete";

// Reviewer
export * from "./reviewer/status";
export * from "./reviewer/feedback";

// Auth
export * from "./auth/config";
export * from "./auth/user";
export * from "./auth/device-code";

// CLI
export * from "./cli/info";
export * from "./cli/search";
export * from "./cli/editable";
export * from "./cli/draft-list";

// MCP
export * from "./mcp/envelope";
export * from "./mcp/tools";
export * from "./mcp/registry";
export * from "./mcp/errors";

// HTTP error envelope
export * from "./error/codes";
export * from "./error/http-envelope";
