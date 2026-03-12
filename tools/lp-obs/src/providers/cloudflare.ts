import type { ProviderCommandOptions, ProviderExecution } from "../core/provider";
import type { ResolvedProfile } from "../core/profile";
import { diagnostic, freshness, makeSection, type Diagnostic } from "../core/result";

type CloudflareCommandName = "traffic" | "edge-errors";
type CloudflareSeriesDimension = "datetimeHour" | "date";

interface CloudflareEnv {
  accountId: string;
  apiToken: string;
  zoneId: string;
}

interface CloudflareGraphqlError {
  message: string;
  path?: string[] | null;
  extensions?: {
    code?: string;
    ray_id?: string;
    timestamp?: string;
  };
}

interface CloudflareCapability {
  accountValidated: boolean;
  zoneValidated: boolean;
  settings: {
    enabled: boolean;
    availableFields: string[];
    maxDuration: number;
    maxNumberOfFields: number;
    maxPageSize: number;
    notOlderThan: number;
  };
  introspection: {
    datasetFields: string[];
    filterFields: string[];
    confidenceFields: string[];
  };
}

interface CloudflareMetricConfidence {
  estimate: number;
  lower: number;
  upper: number;
  sampleSize: number;
  isValid: boolean;
}

interface CloudflareTrafficChunk {
  totals: {
    requests: number;
    visits: number;
    edgeResponseBytes: number;
    confidence: {
      level: number;
      requests: CloudflareMetricConfidence | null;
      visits: CloudflareMetricConfidence | null;
      edgeResponseBytes: CloudflareMetricConfidence | null;
    } | null;
  };
  statusMix: Array<{ count: number; statusCode: number }>;
  topPaths: Array<{ count: number; edgeResponseBytes: number; path: string; visits: number }>;
  timeSeries: Array<{ bucket: string; count: number }>;
}

interface CloudflareEdgeErrorChunk {
  rows: Array<{ count: number; path: string; statusCode: number }>;
}

interface CloudflareGraphqlResponse<TData> {
  data: TData | null;
  errors: CloudflareGraphqlError[] | null;
}

interface CloudflareRequestResult<TData> {
  data: TData | null;
  errors: CloudflareGraphqlError[];
}

const CAPABILITY_QUERY = `
query Capability($account: string!, $zone: string!) {
  viewer {
    accounts(filter: { accountTag: $account }) {
      accountTag
    }
    zones(filter: { zoneTag: $zone }) {
      zoneTag
      settings {
        httpRequestsAdaptiveGroups {
          enabled
          availableFields
          maxDuration
          maxNumberOfFields
          maxPageSize
          notOlderThan
        }
      }
    }
  }
  dataset: __type(name: "ZoneHttpRequestsAdaptiveGroups") {
    fields {
      name
    }
  }
  filter: __type(name: "ZoneHttpRequestsAdaptiveGroupsFilter_InputObject") {
    inputFields {
      name
    }
  }
  confidence: __type(name: "ZoneHttpRequestsAdaptiveGroupsConfidence") {
    fields {
      name
    }
  }
}
`;

const TRAFFIC_TOP_PATH_LIMIT = 10;
const EDGE_ERROR_LIMIT = 20;
const CONFIDENCE_LEVEL = 0.95;

function toRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" ? (value as Record<string, unknown>) : {};
}

function asString(value: unknown): string | null {
  return typeof value === "string" && value.length > 0 ? value : null;
}

function asNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function getCloudflareEnv(profile: ResolvedProfile): { diagnostics: Diagnostic[]; env: CloudflareEnv | null } {
  const apiToken = profile.resolvedEnv["cloudflare.apiToken"];
  const accountId = profile.resolvedEnv["cloudflare.accountId"];
  const zoneId = profile.resolvedEnv["cloudflare.zoneId"];
  const diagnostics: Diagnostic[] = [];

  if (!apiToken) {
    diagnostics.push(diagnostic("CLOUDFLARE_TOKEN_MISSING", "cloudflare.apiToken is not available"));
  }
  if (!accountId) {
    diagnostics.push(diagnostic("CLOUDFLARE_ACCOUNT_MISSING", "cloudflare.accountId is not available"));
  }
  if (!zoneId) {
    diagnostics.push(diagnostic("CLOUDFLARE_ZONE_MISSING", "cloudflare.zoneId is not available"));
  }

  if (diagnostics.length > 0) {
    return { diagnostics, env: null };
  }

  return {
    diagnostics,
    env: {
      apiToken: apiToken as string,
      accountId: accountId as string,
      zoneId: zoneId as string,
    },
  };
}

function selectSeriesDimension(windowSeconds: number): CloudflareSeriesDimension {
  return windowSeconds <= 72 * 60 * 60 ? "datetimeHour" : "date";
}

function countSeriesBuckets(start: Date, end: Date, dimension: CloudflareSeriesDimension): number {
  const seconds = Math.max(1, Math.floor((end.getTime() - start.getTime()) / 1000));
  if (dimension === "date") {
    return Math.max(1, Math.ceil(seconds / 86_400));
  }

  return Math.max(1, Math.ceil(seconds / 3_600));
}

export function splitCloudflareWindow(start: Date, end: Date, maxDurationSeconds: number): Array<{ end: Date; start: Date }> {
  const chunks: Array<{ end: Date; start: Date }> = [];
  let cursor = start.getTime();
  const endMs = end.getTime();
  const maxChunkMs = Math.max(1, maxDurationSeconds) * 1_000;

  while (cursor < endMs) {
    const chunkEnd = Math.min(cursor + maxChunkMs, endMs);
    chunks.push({
      start: new Date(cursor),
      end: new Date(chunkEnd),
    });
    cursor = chunkEnd;
  }

  return chunks;
}

export function buildCloudflareTrafficQuery(
  dimension: CloudflareSeriesDimension,
  seriesLimit: number,
): string {
  return `
query Traffic($zone: string!, $start: Time!, $end: Time!) {
  viewer {
    zones(filter: { zoneTag: $zone }) {
      totals: httpRequestsAdaptiveGroups(limit: 1, orderBy: [count_DESC], filter: { datetime_geq: $start, datetime_lt: $end }) {
        count
        sum {
          visits
          edgeResponseBytes
        }
        confidence(level: ${CONFIDENCE_LEVEL}) {
          level
          count {
            estimate
            lower
            upper
            sampleSize
            isValid
          }
          sum {
            visits {
              estimate
              lower
              upper
              sampleSize
              isValid
            }
            edgeResponseBytes {
              estimate
              lower
              upper
              sampleSize
              isValid
            }
          }
        }
      }
      statusMix: httpRequestsAdaptiveGroups(limit: 10, orderBy: [count_DESC], filter: { datetime_geq: $start, datetime_lt: $end }) {
        dimensions {
          edgeResponseStatus
        }
        count
      }
      topPaths: httpRequestsAdaptiveGroups(limit: ${seriesLimit < TRAFFIC_TOP_PATH_LIMIT ? seriesLimit : TRAFFIC_TOP_PATH_LIMIT}, orderBy: [count_DESC], filter: { datetime_geq: $start, datetime_lt: $end }) {
        dimensions {
          clientRequestPath
        }
        count
        sum {
          visits
          edgeResponseBytes
        }
      }
      timeSeries: httpRequestsAdaptiveGroups(limit: ${seriesLimit}, orderBy: [${dimension}_ASC], filter: { datetime_geq: $start, datetime_lt: $end }) {
        dimensions {
          ${dimension}
        }
        count
      }
    }
  }
}
`;
}

export function buildCloudflareEdgeErrorsQuery(): string {
  return `
query EdgeErrors($zone: string!, $start: Time!, $end: Time!) {
  viewer {
    zones(filter: { zoneTag: $zone }) {
      rows: httpRequestsAdaptiveGroups(limit: ${EDGE_ERROR_LIMIT}, orderBy: [count_DESC], filter: { datetime_geq: $start, datetime_lt: $end, edgeResponseStatus_geq: 500 }) {
        dimensions {
          clientRequestPath
          edgeResponseStatus
        }
        count
      }
    }
  }
}
`;
}

function normalizeCloudflareFailure(errors: CloudflareGraphqlError[]): Diagnostic[] {
  return errors.map((error) => {
    const message = error.message || "Cloudflare GraphQL request failed";
    const lower = message.toLowerCase();
    const code = error.extensions?.code?.toLowerCase();
    const detail = error.extensions?.ray_id
      ? `${message} (ray ${error.extensions.ray_id})`
      : message;

    if (code === "rate-limit" || lower.includes("rate limit") || lower.includes("quota") || lower.includes("too many requests")) {
      return diagnostic("CLOUDFLARE_RATE_LIMIT", "Cloudflare GraphQL rate limit reached", detail);
    }
    if (lower.includes("invalid zone filter")) {
      return diagnostic("CLOUDFLARE_ZONE_INVALID", "Configured Cloudflare zone filter is invalid", detail);
    }
    if (lower.includes("not authorized") || lower.includes("authentication") || lower.includes("permission")) {
      return diagnostic("CLOUDFLARE_AUTH_FAILED", "Cloudflare token cannot read the requested analytics data", detail);
    }
    if (
      lower.includes("unknown field") ||
      lower.includes("cannot query field") ||
      lower.includes("not enabled") ||
      lower.includes("not available")
    ) {
      return diagnostic("CLOUDFLARE_NODE_UNAVAILABLE", "Cloudflare analytics node or field is unavailable", detail);
    }

    return diagnostic("CLOUDFLARE_GRAPHQL_FAILED", "Cloudflare GraphQL returned an error", detail);
  });
}

async function postCloudflareGraphql<TData>(
  env: CloudflareEnv,
  query: string,
  variables: Record<string, unknown>,
  timeoutSeconds: number,
  fetchImpl: typeof fetch,
): Promise<CloudflareRequestResult<TData>> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), timeoutSeconds * 1_000);

  try {
    const response = await fetchImpl("https://api.cloudflare.com/client/v4/graphql", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.apiToken}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ query, variables }),
      signal: controller.signal,
    });

    if (!response.ok) {
      return {
        data: null,
        errors: [
          {
            message: `HTTP ${response.status} ${response.statusText}`,
            extensions: {
              code: response.status === 429 ? "rate-limit" : undefined,
            },
          },
        ],
      };
    }

    const payload = (await response.json()) as CloudflareGraphqlResponse<TData>;
    return {
      data: payload.data ?? null,
      errors: payload.errors ?? [],
    };
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error);
    return {
      data: null,
      errors: [
        {
          message: detail.includes("aborted")
            ? `Cloudflare GraphQL request timed out after ${timeoutSeconds}s`
            : detail,
        },
      ],
    };
  } finally {
    clearTimeout(timeout);
  }
}

function parseCapability(payload: Record<string, unknown>): CloudflareCapability | null {
  const viewer = toRecord(payload.viewer);
  const accounts = Array.isArray(viewer.accounts) ? viewer.accounts : [];
  const zones = Array.isArray(viewer.zones) ? viewer.zones : [];
  const zone = toRecord(zones[0]);
  const settings = toRecord(toRecord(zone.settings).httpRequestsAdaptiveGroups);
  const dataset = toRecord(payload.dataset);
  const filter = toRecord(payload.filter);
  const confidence = toRecord(payload.confidence);

  const availableFields = Array.isArray(settings.availableFields)
    ? settings.availableFields.filter((entry): entry is string => typeof entry === "string")
    : [];
  const datasetFields = Array.isArray(dataset.fields)
    ? dataset.fields
        .map((field) => asString(toRecord(field).name))
        .filter((entry): entry is string => entry !== null)
    : [];
  const filterFields = Array.isArray(filter.inputFields)
    ? filter.inputFields
        .map((field) => asString(toRecord(field).name))
        .filter((entry): entry is string => entry !== null)
    : [];
  const confidenceFields = Array.isArray(confidence.fields)
    ? confidence.fields
        .map((field) => asString(toRecord(field).name))
        .filter((entry): entry is string => entry !== null)
    : [];

  const enabled = settings.enabled === true;
  const maxDuration = asNumber(settings.maxDuration);
  const maxNumberOfFields = asNumber(settings.maxNumberOfFields);
  const maxPageSize = asNumber(settings.maxPageSize);
  const notOlderThan = asNumber(settings.notOlderThan);

  if (
    maxDuration === null ||
    maxNumberOfFields === null ||
    maxPageSize === null ||
    notOlderThan === null
  ) {
    return null;
  }

  return {
    accountValidated: accounts.length > 0,
    zoneValidated: zones.length > 0,
    settings: {
      enabled,
      availableFields,
      maxDuration,
      maxNumberOfFields,
      maxPageSize,
      notOlderThan,
    },
    introspection: {
      datasetFields,
      filterFields,
      confidenceFields,
    },
  };
}

export function summarizeCloudflareCapability(capability: CloudflareCapability): Diagnostic[] {
  const diagnostics: Diagnostic[] = [];
  const requiredAvailableFields = [
    "count",
    "dimensions_clientRequestPath",
    "dimensions_edgeResponseStatus",
    "sum_edgeResponseBytes",
    "sum_visits",
  ];
  const requiredFilters = ["datetime_geq", "datetime_lt", "edgeResponseStatus_geq"];
  const requiredDatasetFields = ["count", "sum", "dimensions", "confidence"];

  if (!capability.accountValidated) {
    diagnostics.push(
      diagnostic("CLOUDFLARE_ACCOUNT_UNREADABLE", "Configured Cloudflare account could not be validated"),
    );
  }
  if (!capability.zoneValidated) {
    diagnostics.push(
      diagnostic("CLOUDFLARE_ZONE_UNREADABLE", "Configured Cloudflare zone could not be validated"),
    );
  }
  if (!capability.settings.enabled) {
    diagnostics.push(
      diagnostic(
        "CLOUDFLARE_ANALYTICS_DISABLED",
        "httpRequestsAdaptiveGroups is disabled for the configured Cloudflare zone",
      ),
    );
  }

  for (const field of requiredAvailableFields) {
    if (!capability.settings.availableFields.includes(field)) {
      diagnostics.push(
        diagnostic("CLOUDFLARE_FIELD_UNAVAILABLE", `Cloudflare settings do not expose ${field}`),
      );
    }
  }

  for (const field of requiredFilters) {
    if (!capability.introspection.filterFields.includes(field)) {
      diagnostics.push(
        diagnostic("CLOUDFLARE_FILTER_UNAVAILABLE", `Cloudflare filter capability ${field} is unavailable`),
      );
    }
  }

  for (const field of requiredDatasetFields) {
    if (!capability.introspection.datasetFields.includes(field)) {
      diagnostics.push(
        diagnostic("CLOUDFLARE_DATASET_UNAVAILABLE", `Cloudflare dataset field ${field} is unavailable`),
      );
    }
  }

  return diagnostics;
}

async function loadCapability(
  profile: ResolvedProfile,
  timeoutSeconds: number,
  fetchImpl: typeof fetch,
): Promise<{ capability: CloudflareCapability | null; diagnostics: Diagnostic[] }> {
  const envState = getCloudflareEnv(profile);
  if (!envState.env) {
    return { capability: null, diagnostics: envState.diagnostics };
  }

  const response = await postCloudflareGraphql<Record<string, unknown>>(
    envState.env,
    CAPABILITY_QUERY,
    {
      account: envState.env.accountId,
      zone: envState.env.zoneId,
    },
    timeoutSeconds,
    fetchImpl,
  );

  if (response.errors.length > 0 && !response.data) {
    return {
      capability: null,
      diagnostics: normalizeCloudflareFailure(response.errors),
    };
  }

  const capability = response.data ? parseCapability(response.data) : null;
  if (!capability) {
    return {
      capability: null,
      diagnostics: [
        diagnostic(
          "CLOUDFLARE_CAPABILITY_PARSE_FAILED",
          "Cloudflare capability preflight returned an unexpected payload",
        ),
      ],
    };
  }

  return {
    capability,
    diagnostics: [...normalizeCloudflareFailure(response.errors), ...summarizeCloudflareCapability(capability)],
  };
}

function normalizeMetricConfidence(payload: unknown): CloudflareMetricConfidence | null {
  const record = toRecord(payload);
  const estimate = asNumber(record.estimate);
  const lower = asNumber(record.lower);
  const upper = asNumber(record.upper);
  const sampleSize = asNumber(record.sampleSize);

  if (estimate === null || lower === null || upper === null || sampleSize === null) {
    return null;
  }

  return {
    estimate,
    lower,
    upper,
    sampleSize,
    isValid: record.isValid === true,
  };
}

function normalizeTrafficChunk(payload: unknown, dimension: CloudflareSeriesDimension): CloudflareTrafficChunk {
  const viewer = toRecord(toRecord(payload).viewer);
  const zones = Array.isArray(viewer.zones) ? viewer.zones : [];
  const zone = toRecord(zones[0]);
  const totals = toRecord((Array.isArray(zone.totals) ? zone.totals : [])[0]);
  const confidence = toRecord(totals.confidence);

  const statusMix = Array.isArray(zone.statusMix)
    ? zone.statusMix.map((entry) => ({
        count: asNumber(toRecord(entry).count) ?? 0,
        statusCode: asNumber(toRecord(toRecord(entry).dimensions).edgeResponseStatus) ?? 0,
      }))
    : [];
  const topPaths = Array.isArray(zone.topPaths)
    ? zone.topPaths.map((entry) => ({
        count: asNumber(toRecord(entry).count) ?? 0,
        edgeResponseBytes: asNumber(toRecord(toRecord(entry).sum).edgeResponseBytes) ?? 0,
        path: asString(toRecord(toRecord(entry).dimensions).clientRequestPath) ?? "(unknown)",
        visits: asNumber(toRecord(toRecord(entry).sum).visits) ?? 0,
      }))
    : [];
  const timeSeries = Array.isArray(zone.timeSeries)
    ? zone.timeSeries.map((entry) => ({
        bucket:
          asString(toRecord(toRecord(entry).dimensions)[dimension]) ??
          asString(toRecord(toRecord(entry).dimensions).datetimeHour) ??
          asString(toRecord(toRecord(entry).dimensions).date) ??
          "(unknown)",
        count: asNumber(toRecord(entry).count) ?? 0,
      }))
    : [];

  return {
    totals: {
      requests: asNumber(totals.count) ?? 0,
      visits: asNumber(toRecord(totals.sum).visits) ?? 0,
      edgeResponseBytes: asNumber(toRecord(totals.sum).edgeResponseBytes) ?? 0,
      confidence:
        Object.keys(confidence).length === 0
          ? null
          : {
              level: asNumber(confidence.level) ?? CONFIDENCE_LEVEL,
              requests: normalizeMetricConfidence(confidence.count),
              visits: normalizeMetricConfidence(toRecord(confidence.sum).visits),
              edgeResponseBytes: normalizeMetricConfidence(toRecord(confidence.sum).edgeResponseBytes),
            },
    },
    statusMix,
    topPaths,
    timeSeries,
  };
}

function normalizeEdgeErrorChunk(payload: unknown): CloudflareEdgeErrorChunk {
  const viewer = toRecord(toRecord(payload).viewer);
  const zones = Array.isArray(viewer.zones) ? viewer.zones : [];
  const zone = toRecord(zones[0]);
  const rows = Array.isArray(zone.rows)
    ? zone.rows.map((entry) => ({
        count: asNumber(toRecord(entry).count) ?? 0,
        path: asString(toRecord(toRecord(entry).dimensions).clientRequestPath) ?? "(unknown)",
        statusCode: asNumber(toRecord(toRecord(entry).dimensions).edgeResponseStatus) ?? 0,
      }))
    : [];

  return { rows };
}

function mergeConfidence(
  left: CloudflareMetricConfidence | null,
  right: CloudflareMetricConfidence | null,
): CloudflareMetricConfidence | null {
  if (!left) {
    return right;
  }
  if (!right) {
    return left;
  }

  return {
    estimate: left.estimate + right.estimate,
    lower: left.lower + right.lower,
    upper: left.upper + right.upper,
    sampleSize: left.sampleSize + right.sampleSize,
    isValid: left.isValid && right.isValid,
  };
}

function aggregateTrafficChunks(chunks: CloudflareTrafficChunk[]): CloudflareTrafficChunk {
  const statusCounts = new Map<number, number>();
  const topPathMap = new Map<string, { count: number; edgeResponseBytes: number; path: string; visits: number }>();
  const seriesMap = new Map<string, number>();

  let requests = 0;
  let visits = 0;
  let edgeResponseBytes = 0;
  let confidenceLevel: number | null = null;
  let requestConfidence: CloudflareMetricConfidence | null = null;
  let visitConfidence: CloudflareMetricConfidence | null = null;
  let byteConfidence: CloudflareMetricConfidence | null = null;

  for (const chunk of chunks) {
    requests += chunk.totals.requests;
    visits += chunk.totals.visits;
    edgeResponseBytes += chunk.totals.edgeResponseBytes;

    if (chunk.totals.confidence) {
      confidenceLevel = chunk.totals.confidence.level;
      requestConfidence = mergeConfidence(requestConfidence, chunk.totals.confidence.requests);
      visitConfidence = mergeConfidence(visitConfidence, chunk.totals.confidence.visits);
      byteConfidence = mergeConfidence(byteConfidence, chunk.totals.confidence.edgeResponseBytes);
    }

    for (const row of chunk.statusMix) {
      statusCounts.set(row.statusCode, (statusCounts.get(row.statusCode) ?? 0) + row.count);
    }
    for (const row of chunk.topPaths) {
      const existing = topPathMap.get(row.path);
      if (existing) {
        existing.count += row.count;
        existing.edgeResponseBytes += row.edgeResponseBytes;
        existing.visits += row.visits;
      } else {
        topPathMap.set(row.path, { ...row });
      }
    }
    for (const row of chunk.timeSeries) {
      seriesMap.set(row.bucket, (seriesMap.get(row.bucket) ?? 0) + row.count);
    }
  }

  return {
    totals: {
      requests,
      visits,
      edgeResponseBytes,
      confidence:
        confidenceLevel === null
          ? null
          : {
              level: confidenceLevel,
              requests: requestConfidence,
              visits: visitConfidence,
              edgeResponseBytes: byteConfidence,
            },
    },
    statusMix: [...statusCounts.entries()]
      .map(([statusCode, count]) => ({ statusCode, count }))
      .sort((left, right) => right.count - left.count || left.statusCode - right.statusCode),
    topPaths: [...topPathMap.values()]
      .sort((left, right) => right.count - left.count || left.path.localeCompare(right.path))
      .slice(0, TRAFFIC_TOP_PATH_LIMIT),
    timeSeries: [...seriesMap.entries()]
      .map(([bucket, count]) => ({ bucket, count }))
      .sort((left, right) => left.bucket.localeCompare(right.bucket)),
  };
}

function aggregateEdgeErrorChunks(chunks: CloudflareEdgeErrorChunk[]) {
  const byPathStatus = new Map<string, { count: number; path: string; statusCode: number }>();

  for (const chunk of chunks) {
    for (const row of chunk.rows) {
      const key = `${row.path}::${row.statusCode}`;
      const existing = byPathStatus.get(key);
      if (existing) {
        existing.count += row.count;
      } else {
        byPathStatus.set(key, { ...row });
      }
    }
  }

  const rows = [...byPathStatus.values()].sort(
    (left, right) => right.count - left.count || left.path.localeCompare(right.path),
  );
  const byPath = new Map<string, { path: string; statuses: Array<{ count: number; statusCode: number }>; total: number }>();

  for (const row of rows) {
    const existing = byPath.get(row.path);
    if (existing) {
      existing.total += row.count;
      existing.statuses.push({ count: row.count, statusCode: row.statusCode });
    } else {
      byPath.set(row.path, {
        path: row.path,
        total: row.count,
        statuses: [{ count: row.count, statusCode: row.statusCode }],
      });
    }
  }

  return {
    rows: rows.slice(0, EDGE_ERROR_LIMIT),
    paths: [...byPath.values()]
      .map((entry) => ({
        ...entry,
        statuses: entry.statuses.sort((left, right) => right.count - left.count || left.statusCode - right.statusCode),
      }))
      .sort((left, right) => right.total - left.total || left.path.localeCompare(right.path))
      .slice(0, EDGE_ERROR_LIMIT),
  };
}

async function fetchTrafficWindow(
  env: CloudflareEnv,
  timeoutSeconds: number,
  fetchImpl: typeof fetch,
  start: Date,
  end: Date,
): Promise<{ diagnostics: Diagnostic[]; result: CloudflareTrafficChunk | null }> {
  const dimension = selectSeriesDimension(Math.floor((end.getTime() - start.getTime()) / 1_000));
  const seriesLimit = countSeriesBuckets(start, end, dimension);
  const response = await postCloudflareGraphql<Record<string, unknown>>(
    env,
    buildCloudflareTrafficQuery(dimension, seriesLimit),
    {
      zone: env.zoneId,
      start: start.toISOString(),
      end: end.toISOString(),
    },
    timeoutSeconds,
    fetchImpl,
  );

  return {
    diagnostics: normalizeCloudflareFailure(response.errors),
    result: response.data ? normalizeTrafficChunk(response.data, dimension) : null,
  };
}

async function fetchEdgeErrorWindow(
  env: CloudflareEnv,
  timeoutSeconds: number,
  fetchImpl: typeof fetch,
  start: Date,
  end: Date,
): Promise<{ diagnostics: Diagnostic[]; result: CloudflareEdgeErrorChunk | null }> {
  const response = await postCloudflareGraphql<Record<string, unknown>>(
    env,
    buildCloudflareEdgeErrorsQuery(),
    {
      zone: env.zoneId,
      start: start.toISOString(),
      end: end.toISOString(),
    },
    timeoutSeconds,
    fetchImpl,
  );

  return {
    diagnostics: normalizeCloudflareFailure(response.errors),
    result: response.data ? normalizeEdgeErrorChunk(response.data) : null,
  };
}

function buildFallbackSurfaceData() {
  return {
    observatory: {
      available: false,
      backend: "dashboard",
      source: "cloudflare-observatory",
      summary: "Dashboard-only fallback until a stable export path is added.",
    },
    webAnalytics: {
      available: false,
      backend: "dashboard",
      source: "cloudflare-web-analytics",
      summary: "Dashboard-only fallback for browser performance and visit metrics.",
    },
  };
}

function buildSamplingWarnings(
  capability: CloudflareCapability,
  chunkCount: number,
  aggregated: CloudflareTrafficChunk,
): Diagnostic[] {
  const warnings = [
    diagnostic(
      "CLOUDFLARE_ADAPTIVE_SAMPLING",
      "Cloudflare traffic data comes from the adaptive dataset and may be sampled",
      `Dataset notOlderThan=${capability.settings.notOlderThan}s maxDuration=${capability.settings.maxDuration}s`,
    ),
  ];

  if (chunkCount > 1) {
    warnings.push(
      diagnostic(
        "CLOUDFLARE_WINDOW_CHUNKED",
        "The requested Cloudflare window exceeded maxDuration and was aggregated client-side",
        `chunks=${chunkCount} maxDurationSeconds=${capability.settings.maxDuration}`,
      ),
    );
  }

  if (aggregated.totals.confidence && aggregated.totals.confidence.requests?.isValid === false) {
    warnings.push(
      diagnostic(
        "CLOUDFLARE_CONFIDENCE_INVALID",
        "Cloudflare confidence intervals for request totals are present but marked invalid",
      ),
    );
  }

  return warnings;
}

async function executeTraffic(options: ProviderCommandOptions): Promise<ProviderExecution> {
  if (!options.window) {
    throw new Error("cloudflare traffic requires --last or --since/--until");
  }

  const fetchImpl = options.fetchImpl ?? fetch;
  const capabilityState = await loadCapability(options.profile, options.timeoutSeconds, fetchImpl);
  const envState = getCloudflareEnv(options.profile);

  if (!envState.env || !capabilityState.capability) {
    const warnings = [...envState.diagnostics, ...capabilityState.diagnostics];
    const section = makeSection({
      id: "cloudflare-traffic",
      title: "Cloudflare traffic",
      status: "unavailable",
      source: "cloudflare-graphql",
      backend: "api",
      summary: "Cloudflare traffic is unavailable because capability preflight failed.",
      freshness: freshness("unavailable", "Cloudflare traffic could not be queried."),
      warnings,
      errors: [],
      data: {
        capability: capabilityState.capability,
        fallbackSurfaces: buildFallbackSurfaceData(),
      },
    });

    return {
      section,
      summary: section.summary,
      data: section.data as Record<string, unknown>,
      warnings,
      freshness: section.freshness,
    };
  }

  const chunks = splitCloudflareWindow(
    options.window.start,
    options.window.end,
    capabilityState.capability.settings.maxDuration,
  );
  const chunkResults = await Promise.all(
    chunks.map((chunk) =>
      fetchTrafficWindow(envState.env as CloudflareEnv, options.timeoutSeconds, fetchImpl, chunk.start, chunk.end),
    ),
  );
  const compareChunks =
    options.compareWindow
      ? splitCloudflareWindow(
          options.compareWindow.start,
          options.compareWindow.end,
          capabilityState.capability.settings.maxDuration,
        )
      : [];
  const compareResults = await Promise.all(
    compareChunks.map((chunk) =>
      fetchTrafficWindow(envState.env as CloudflareEnv, options.timeoutSeconds, fetchImpl, chunk.start, chunk.end),
    ),
  );

  const diagnostics = [
    ...capabilityState.diagnostics,
    ...chunkResults.flatMap((result) => result.diagnostics),
    ...compareResults.flatMap((result) => result.diagnostics),
  ];
  const currentChunks = chunkResults
    .map((result) => result.result)
    .filter((result): result is CloudflareTrafficChunk => result !== null);
  const compareChunkValues = compareResults
    .map((result) => result.result)
    .filter((result): result is CloudflareTrafficChunk => result !== null);

  if (currentChunks.length === 0) {
    const section = makeSection({
      id: "cloudflare-traffic",
      title: "Cloudflare traffic",
      status: "unavailable",
      source: "cloudflare-graphql",
      backend: "api",
      summary: "Cloudflare traffic queries failed for the selected window.",
      freshness: freshness("unavailable", "Cloudflare traffic queries did not return usable data."),
      warnings: diagnostics,
      errors: [],
      data: {
        capability: capabilityState.capability,
        fallbackSurfaces: buildFallbackSurfaceData(),
      },
    });

    return {
      section,
      summary: section.summary,
      data: section.data as Record<string, unknown>,
      warnings: diagnostics,
      freshness: section.freshness,
    };
  }

  const current = aggregateTrafficChunks(currentChunks);
  const compare = compareChunkValues.length > 0 ? aggregateTrafficChunks(compareChunkValues) : null;
  const current5xx = current.statusMix
    .filter((row) => row.statusCode >= 500)
    .reduce((total, row) => total + row.count, 0);
  const requestDelta = compare ? current.totals.requests - compare.totals.requests : null;
  const requestDeltaPercent =
    compare && compare.totals.requests > 0
      ? ((current.totals.requests - compare.totals.requests) / compare.totals.requests) * 100
      : null;
  const warnings = [...diagnostics, ...buildSamplingWarnings(capabilityState.capability, chunks.length, current)];
  const status = diagnostics.length > 0 ? "partial" : "ok";
  const summary =
    requestDelta === null
      ? `${current.totals.requests} Cloudflare requests and ${current5xx} edge 5xx responses in the selected window.`
      : `${current.totals.requests} Cloudflare requests (${requestDelta >= 0 ? "+" : ""}${requestDelta}, ${requestDeltaPercent?.toFixed(1) ?? "n/a"}%) and ${current5xx} edge 5xx responses in the selected window.`;
  const observedAt = options.now?.toISOString() ?? new Date().toISOString();

  const section = makeSection({
    id: "cloudflare-traffic",
    title: "Cloudflare traffic",
    status,
    source: "cloudflare-graphql",
    backend: "api",
    summary,
    freshness: freshness("fresh", "Cloudflare GraphQL traffic data is current but adaptively sampled.", {
      observedAt,
      maxAgeSeconds: 300,
    }),
    warnings,
    errors: [],
    data: {
      capability: capabilityState.capability,
      compare:
        compare === null
          ? null
          : {
              statusMix: compare.statusMix,
              totals: compare.totals,
            },
      current,
      fallbackSurfaces: buildFallbackSurfaceData(),
      sampling: {
        chunked: chunks.length > 1,
        confidenceLevel: current.totals.confidence?.level ?? CONFIDENCE_LEVEL,
        dataset: options.profile.config.cloudflare.primaryDataset,
        kind: "adaptive",
      },
    },
  });

  return {
    section,
    summary,
    data: section.data as Record<string, unknown>,
    warnings,
    freshness: section.freshness,
  };
}

async function executeEdgeErrors(options: ProviderCommandOptions): Promise<ProviderExecution> {
  if (!options.window) {
    throw new Error("cloudflare edge-errors requires --last or --since/--until");
  }

  const fetchImpl = options.fetchImpl ?? fetch;
  const capabilityState = await loadCapability(options.profile, options.timeoutSeconds, fetchImpl);
  const envState = getCloudflareEnv(options.profile);

  if (!envState.env || !capabilityState.capability) {
    const warnings = [...envState.diagnostics, ...capabilityState.diagnostics];
    const section = makeSection({
      id: "cloudflare-edge-errors",
      title: "Cloudflare edge errors",
      status: "unavailable",
      source: "cloudflare-graphql",
      backend: "api",
      summary: "Cloudflare edge-error data is unavailable because capability preflight failed.",
      freshness: freshness("unavailable", "Cloudflare edge-error data could not be queried."),
      warnings,
      errors: [],
      data: {
        capability: capabilityState.capability,
        fallbackSurfaces: buildFallbackSurfaceData(),
      },
    });

    return {
      section,
      summary: section.summary,
      data: section.data as Record<string, unknown>,
      warnings,
      freshness: section.freshness,
    };
  }

  const chunks = splitCloudflareWindow(
    options.window.start,
    options.window.end,
    capabilityState.capability.settings.maxDuration,
  );
  const results = await Promise.all(
    chunks.map((chunk) =>
      fetchEdgeErrorWindow(envState.env as CloudflareEnv, options.timeoutSeconds, fetchImpl, chunk.start, chunk.end),
    ),
  );
  const compareChunks =
    options.compareWindow
      ? splitCloudflareWindow(
          options.compareWindow.start,
          options.compareWindow.end,
          capabilityState.capability.settings.maxDuration,
        )
      : [];
  const compareResults = await Promise.all(
    compareChunks.map((chunk) =>
      fetchEdgeErrorWindow(envState.env as CloudflareEnv, options.timeoutSeconds, fetchImpl, chunk.start, chunk.end),
    ),
  );

  const diagnostics = [
    ...capabilityState.diagnostics,
    ...results.flatMap((result) => result.diagnostics),
    ...compareResults.flatMap((result) => result.diagnostics),
  ];
  const currentValues = results
    .map((result) => result.result)
    .filter((result): result is CloudflareEdgeErrorChunk => result !== null);
  const compareValues = compareResults
    .map((result) => result.result)
    .filter((result): result is CloudflareEdgeErrorChunk => result !== null);

  if (currentValues.length === 0) {
    const section = makeSection({
      id: "cloudflare-edge-errors",
      title: "Cloudflare edge errors",
      status: "unavailable",
      source: "cloudflare-graphql",
      backend: "api",
      summary: "Cloudflare edge-error queries failed for the selected window.",
      freshness: freshness("unavailable", "Cloudflare edge-error queries did not return usable data."),
      warnings: diagnostics,
      errors: [],
      data: {
        capability: capabilityState.capability,
        fallbackSurfaces: buildFallbackSurfaceData(),
      },
    });

    return {
      section,
      summary: section.summary,
      data: section.data as Record<string, unknown>,
      warnings: diagnostics,
      freshness: section.freshness,
    };
  }

  const current = aggregateEdgeErrorChunks(currentValues);
  const compare = compareValues.length > 0 ? aggregateEdgeErrorChunks(compareValues) : null;
  const totalErrors = current.rows.reduce((total, row) => total + row.count, 0);
  const compareTotal = compare ? compare.rows.reduce((total, row) => total + row.count, 0) : null;
  const warnings = [
    ...diagnostics,
    diagnostic(
      "CLOUDFLARE_EDGE_ERRORS_SAMPLED",
      "Cloudflare edge-error counts come from the adaptive traffic dataset",
    ),
  ];
  const status = diagnostics.length > 0 ? "partial" : "ok";
  const summary =
    compareTotal === null
      ? `${totalErrors} Cloudflare edge 5xx requests across ${current.paths.length} paths.`
      : `${totalErrors} Cloudflare edge 5xx requests across ${current.paths.length} paths (${compareTotal === 0 ? "no previous errors" : `${totalErrors - compareTotal >= 0 ? "+" : ""}${totalErrors - compareTotal} vs compare window`}).`;

  const section = makeSection({
    id: "cloudflare-edge-errors",
    title: "Cloudflare edge errors",
    status,
    source: "cloudflare-graphql",
    backend: "api",
    summary,
    freshness: freshness("fresh", "Cloudflare edge-error breakdowns are current but adaptively sampled.", {
      observedAt: options.now?.toISOString() ?? new Date().toISOString(),
      maxAgeSeconds: 300,
    }),
    warnings,
    errors: [],
    data: {
      capability: capabilityState.capability,
      compare,
      current,
      fallbackSurfaces: buildFallbackSurfaceData(),
      sampling: {
        chunked: chunks.length > 1,
        dataset: options.profile.config.cloudflare.primaryDataset,
        kind: "adaptive",
      },
    },
  });

  return {
    section,
    summary,
    data: section.data as Record<string, unknown>,
    warnings,
    freshness: section.freshness,
  };
}

export async function executeCloudflareCommand(
  command: CloudflareCommandName,
  options: ProviderCommandOptions,
): Promise<ProviderExecution> {
  switch (command) {
    case "traffic":
      return executeTraffic(options);
    case "edge-errors":
      return executeEdgeErrors(options);
  }
}
