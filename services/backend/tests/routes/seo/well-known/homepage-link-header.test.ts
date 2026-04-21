/**
 * Homepage Link header — verifies the RFC 8288 value advertised on
 * GET /. The full end-to-end path depends on a built frontend dist and
 * is exercised in the local smoke script; here we unit-test the header
 * shape to guard against silent rot.
 */

import { describe, expect, test } from "bun:test";

import { HOMEPAGE_LINK_HEADER } from "../../../../src/routes/seo/spa";

describe("HOMEPAGE_LINK_HEADER", () => {
  test("is a comma-separated RFC 8288 string", () => {
    expect(HOMEPAGE_LINK_HEADER).toContain(",");
    // Each part must look like `<uri>; rel="name"` with optional type=.
    for (const part of HOMEPAGE_LINK_HEADER.split(", ")) {
      expect(part).toMatch(/^<[^>]+>;\s*rel="[^"]+"/);
    }
  });

  test("advertises every well-known agent surface", () => {
    const rels = [
      "agent-manifest",
      "mcp",
      "mcp-server-card",
      "api-catalog",
      "agent-skills",
      "sitemap",
      "service-doc",
      "alternate",
    ];
    for (const rel of rels) {
      expect(HOMEPAGE_LINK_HEADER).toContain(`rel="${rel}"`);
    }
  });

  test("advertises a rel=alternate markdown representation of /", () => {
    expect(HOMEPAGE_LINK_HEADER).toContain(
      '</>; rel="alternate"; type="text/markdown; charset=utf-8; variant=GFM"',
    );
  });

  test("well-known URLs resolve to the correct paths", () => {
    expect(HOMEPAGE_LINK_HEADER).toContain(
      "</.well-known/localpulse/index.json>",
    );
    expect(HOMEPAGE_LINK_HEADER).toContain("</mcp>");
    expect(HOMEPAGE_LINK_HEADER).toContain(
      "</.well-known/mcp/server-card.json>",
    );
    expect(HOMEPAGE_LINK_HEADER).toContain("</.well-known/api-catalog>");
    expect(HOMEPAGE_LINK_HEADER).toContain(
      "</.well-known/agent-skills/index.json>",
    );
    expect(HOMEPAGE_LINK_HEADER).toContain("</sitemap.xml>");
    expect(HOMEPAGE_LINK_HEADER).toContain("</dev>");
  });

  test("agent-manifest is the first rel — the single-fetch entry point", () => {
    const first = HOMEPAGE_LINK_HEADER.split(", ", 2)[0]!;
    expect(first).toContain('rel="agent-manifest"');
    expect(first).toContain("</.well-known/localpulse/index.json>");
  });
});
