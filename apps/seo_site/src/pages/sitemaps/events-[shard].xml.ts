import type { APIRoute } from "astro";

export const prerender = false;

export const GET: APIRoute = async ({ params }) => {
  const shard = Number.parseInt(params.shard || "", 10);
  if (!Number.isFinite(shard) || shard < 1) {
    return new Response("Sitemap shard not found", { status: 404 });
  }
  return new Response(null, {
    status: 307,
    headers: {
      location: "/sitemap.xml",
    },
  });
};
