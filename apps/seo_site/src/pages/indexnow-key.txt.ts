import type { APIRoute } from "astro";

import { proxyFrontendPath } from "../lib/seoApi";

export const prerender = false;

export const GET: APIRoute = async () => {
  return proxyFrontendPath("/indexnow-key.txt");
};
