import type { APIRoute } from "astro";

import { REVALIDATE_RESPONSE_CACHE_CONTROL } from "../../lib/constants";

interface RevalidateRequestBody {
  path?: string;
}

function normalizePath(rawPath: string): string {
  const trimmed = rawPath.trim();
  if (!trimmed) return "/";
  if (trimmed.startsWith("/")) return trimmed;
  return `/${trimmed}`;
}

function isAuthorized(request: Request): boolean {
  const expectedToken = process.env.ASTRO_REVALIDATE_TOKEN?.trim();
  if (!expectedToken) {
    return true;
  }
  const authHeader = request.headers.get("authorization") || "";
  return authHeader === `Bearer ${expectedToken}`;
}

export const prerender = false;

export const POST: APIRoute = async ({ request }) => {
  if (!isAuthorized(request)) {
    return new Response(
      JSON.stringify({
        ok: false,
        error: "unauthorized",
      }),
      {
        status: 401,
        headers: {
          "cache-control": REVALIDATE_RESPONSE_CACHE_CONTROL,
          "content-type": "application/json; charset=utf-8",
        },
      },
    );
  }

  let parsed: RevalidateRequestBody | null = null;
  try {
    parsed = (await request.json()) as RevalidateRequestBody;
  } catch {
    parsed = null;
  }

  const requestedPath = normalizePath(parsed?.path || "/");
  return new Response(
    JSON.stringify({
      ok: true,
      path: requestedPath,
      revalidated: true,
      mode: "ssr-pass-through",
    }),
    {
      status: 200,
      headers: {
        "cache-control": REVALIDATE_RESPONSE_CACHE_CONTROL,
        "content-type": "application/json; charset=utf-8",
      },
    },
  );
};
