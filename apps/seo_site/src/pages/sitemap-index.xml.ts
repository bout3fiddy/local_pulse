import type { APIRoute } from "astro";

export const prerender = false;

export const GET: APIRoute = async () => {
  return new Response(null, {
    status: 307,
    headers: {
      location: "/sitemap.xml",
    },
  });
};
