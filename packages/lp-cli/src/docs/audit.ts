/**
 * Re-export shim — audit constants live in `@localpulse/api-contracts/docs`
 * so the backend can serve them at `/.well-known/localpulse/audit-checks.json`
 * without depending on the CLI package.
 */
export {
  AUDIT_CHECKS,
  AUDIT_DESCRIPTION,
  AUDIT_EXAMPLE,
  AUDIT_JSON_NOTE,
  PUBLISH_QUALITY_TIPS,
  PUBLISH_MEDIA_TYPES,
} from "@localpulse/api-contracts/docs";
