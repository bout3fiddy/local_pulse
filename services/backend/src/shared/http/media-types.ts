/**
 * Canonical media-type strings used by content-negotiating routes.
 * Kept in one place so the Content-Type on the wire, the offered-set
 * in Accept negotiation, and the `type="..."` in Link alternates never
 * drift apart.
 */

export const MEDIA_TYPE_HTML = "text/html; charset=utf-8";
export const MEDIA_TYPE_JSON = "application/json; charset=utf-8";
export const MEDIA_TYPE_MARKDOWN_GFM =
  "text/markdown; charset=utf-8; variant=GFM";
