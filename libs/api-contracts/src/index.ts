/**
 * @localpulse/api-contracts — public barrel.
 *
 * Every cross-service shape (backend ↔ frontend ↔ CLI) lives here.
 */

// Shared primitives
export * from "./shared/datetime";
export * from "./shared/date-runs";
export * from "./shared/nullable";
export * from "./shared/pagination";
export * from "./shared/pricing";
export * from "./shared/tags";

// Time-intent registries + cross-surface limits/cache constants
export * from "./search/intents";
export * from "./search/limits";

// Slug + URL grammar
export * from "./slugs";

// SEO-shared constants (LCP preload sizes)
export * from "./seo";

// Locale data
export * from "./data/locale";

// Events + Catalog
export * from "./events/catalog";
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

// Anonymous daily counts
export * from "./counts/count";

// Embeds
export * from "./embeds";

// Drafts (retained for local-only write CLI + PublishService)
export * from "./drafts/event-draft-data";
export * from "./drafts/event-input";
export * from "./drafts/validate";
export * from "./drafts/draft";
export * from "./drafts/media";
export * from "./drafts/publish";

// Editorial-audit rule registry
export * from "./audit";

// JSON Schema projection of EventInputObjectSchema
export * from "./schema";

// Entities
export * from "./entities/entity";

// Media
export * from "./media/poster-media";
export * from "./media/upload-policy";

// MCP
export * from "./mcp/envelope";
export * from "./mcp/tools";
export * from "./mcp/registry";
export * from "./mcp/errors";

// HTTP error envelope
export * from "./error/codes";
export * from "./error/http-envelope";
