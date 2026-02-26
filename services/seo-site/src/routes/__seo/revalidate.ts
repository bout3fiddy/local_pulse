import { invalidateEventPayloadCacheByPath } from "~/lib/seoApi";

const EVENT_PATH_PREFIX = "/events/";
const AUTH_HEADER_PREFIX = "Bearer ";

type PostRequestBody = {
  path?: unknown;
};

function jsonResponse(status: number, payload: Record<string, unknown>): Response {
  return new Response(JSON.stringify(payload), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
}

function getRuntimeEnv(): Record<string, string | undefined> {
  const globalWithProcess = globalThis as typeof globalThis & {
    process?: { env?: Record<string, string | undefined> };
  };
  return globalWithProcess.process?.env ?? {};
}

function normalizePath(value: string): string {
  const trimmed = value.trim();
  if (!trimmed) return "";
  if (trimmed.startsWith("http://") || trimmed.startsWith("https://")) {
    try {
      const parsed = new URL(trimmed);
      return parsed.pathname || "";
    } catch {
      return "";
    }
  }
  return trimmed;
}

function extractBearerToken(authorization: string | null): string {
  if (!authorization) return "";
  if (!authorization.startsWith(AUTH_HEADER_PREFIX)) return "";
  return authorization.slice(AUTH_HEADER_PREFIX.length).trim();
}

export async function POST({ request }: { request: Request }): Promise<Response> {
  let body: PostRequestBody;
  try {
    body = (await request.json()) as PostRequestBody;
  } catch {
    return jsonResponse(400, { error: "Invalid JSON body" });
  }

  const rawPath = typeof body.path === "string" ? body.path : "";
  const normalizedPath = normalizePath(rawPath);
  if (!normalizedPath.startsWith(EVENT_PATH_PREFIX)) {
    return jsonResponse(422, { error: "Path must target /events/* routes" });
  }

  const env = getRuntimeEnv();
  const configuredToken = env.SEO_REVALIDATE_TOKEN?.trim() || "";
  if (!configuredToken) {
    return jsonResponse(503, { error: "Revalidation token is not configured" });
  }

  const incomingToken = extractBearerToken(request.headers.get("Authorization"));
  if (!incomingToken || incomingToken !== configuredToken) {
    return jsonResponse(401, { error: "Unauthorized" });
  }

  const invalidated = invalidateEventPayloadCacheByPath(normalizedPath);
  return jsonResponse(200, {
    ok: true,
    path: normalizedPath,
    invalidated,
  });
}
