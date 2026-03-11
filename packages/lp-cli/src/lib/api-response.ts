export type ApiResponseBody = Record<string, unknown> & {
  detail?: unknown;
  error?: unknown;
  bodySnippet?: unknown;
};

export class CliApiError extends Error {
  readonly httpStatus: number;
  readonly body?: ApiResponseBody;

  constructor(message: string, options: { httpStatus: number; body?: ApiResponseBody }) {
    super(message);
    this.name = "CliApiError";
    this.httpStatus = options.httpStatus;
    this.body = options.body;
  }
}

export function extractApiErrorMessage(payload: ApiResponseBody, fallback: string): string {
  if (typeof payload.detail === "string") {
    return payload.detail;
  }
  if (typeof payload.error === "string") {
    return payload.error;
  }
  return fallback;
}

export async function parseApiJsonBody(response: Response): Promise<ApiResponseBody> {
  const text = await response.text();
  if (!text.trim()) {
    return {};
  }

  let parsed: unknown;
  try {
    parsed = JSON.parse(text) as unknown;
  } catch {
    const bodySnippet = text.slice(0, 200);
    if (!response.ok) {
      throw new CliApiError("API returned a non-JSON error response", {
        httpStatus: response.status,
        body: bodySnippet ? { bodySnippet } : undefined,
      });
    }
    throw new Error("API returned a non-JSON response");
  }

  if (!isApiResponseBody(parsed)) {
    if (!response.ok) {
      throw new CliApiError("API returned a non-object error response", {
        httpStatus: response.status,
      });
    }
    throw new Error("API returned a non-object JSON response");
  }

  return parsed;
}

export function isApiResponseBody(value: unknown): value is ApiResponseBody {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
