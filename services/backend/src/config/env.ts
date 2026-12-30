/**
 * Settings loader (Zod).
 *
 * Lazy-initialized: tests can mutate `process.env` and call `loadSettings()`
 * to get a fresh instance. `getSettings()` caches outside of tests to avoid
 * repeated parsing.
 *
 * Sub-objects: runtime / services / external / storage / r2 / dedupe /
 * locale / auth / media / cli / sentry / dev / ingestion / mcp / google /
 * reviewer.
 */

import { MAX_VIDEO_BYTES } from "@localpulse/api-contracts";
import { z } from "zod";

import {
  asBool,
  asInt,
  asNumber,
  asOptionalString,
  asRequiredString,
  firstDefined,
  isTestEnv,
  parseCsv,
} from "./coerce";

// ---------------------------------------------------------------------------
// Defaults
// ---------------------------------------------------------------------------

const DEFAULT_APP_NAME = "Local Pulse";
const DEFAULT_ENVIRONMENT = "development";
const DEFAULT_SITE_URL = "http://localhost:8000";
const DEFAULT_INGESTION_API_URL = "http://localhost:8001";
const DEFAULT_INGESTION_PATH_PREFIX = "/ingestion";
const DEFAULT_FRONTEND_DIST_DIR = "services/public-runtime/dist";
const DEFAULT_GOOGLE_PLACES_AUTOCOMPLETE_API_URL =
  "https://places.googleapis.com/v1/places:autocomplete";
const DEFAULT_GOOGLE_PLACES_DETAILS_API_URL_BASE =
  "https://places.googleapis.com/v1/places";
const DEFAULT_GOOGLE_MAPS_SEARCH_BASE_URL =
  "https://www.google.com/maps/search";
const DEFAULT_POSTER_STORAGE_DIR = "storage/posters";
const DEFAULT_AVATAR_BUCKET_NAME = "user-avatars";
const DEFAULT_AVATAR_STORAGE_PREFIX = "avatars";
const DEFAULT_DRAFTS_BUCKET_NAME = "drafts";
const DEFAULT_MAX_POSTER_MEDIA_FILES = 3;
const DEFAULT_MAX_POSTER_VIDEO_FILES = 1;
// Default matches the advertised contract cap (`MAX_VIDEO_BYTES`) so the
// client-side picker (`fileValidation.ts`) and the server accept the
// same ceiling. Operators can still narrow this at runtime via
// `MAX_VIDEO_UPLOAD_BYTES`; the default is no longer a UI trap.
const DEFAULT_MAX_VIDEO_UPLOAD_BYTES = MAX_VIDEO_BYTES;
const DEFAULT_VIDEO_TRANSCODE_MAX_WIDTH = 720;
const DEFAULT_VIDEO_TRANSCODE_MAX_HEIGHT = 1080;
const DEFAULT_VIDEO_TRANSCODE_CRF = 28;
const DEFAULT_VIDEO_TRANSCODE_PRESET = "veryfast";
const DEFAULT_VIDEO_TRANSCODE_AUDIO_BITRATE = "128k";
const DEFAULT_VIDEO_POSTER_FRAME_OFFSET_SECONDS = 1.0;
const DEFAULT_POSTER_MEDIA_PREFIX = "media";
const DEFAULT_FFMPEG_PATH = "ffmpeg";
const DEFAULT_FFPROBE_PATH = "ffprobe";
const DEFAULT_DEDUP_STRONG_MATCH_THRESHOLD = 0.82;
const DEFAULT_DEDUP_MAX_CANDIDATES = 25;
const DEFAULT_DEDUP_DATE_WINDOW_HOURS = 48;
const DEFAULT_TIMEZONE = "UTC";
const DEFAULT_CURRENCY = "USD";
const DEFAULT_AUTH_BYPASS_USER_EMAIL = "local-dev@example.com";
const DEFAULT_AUTH_BYPASS_USER_ID = "00000000-0000-0000-0000-000000000000";
const DEFAULT_AUTH_BYPASS_TOKEN = "local-auth-bypass-token";
const DEFAULT_CLI_TOKEN_TTL_DAYS = 30;
const DEFAULT_CLI_MAX_ACTIVE_TOKENS_PER_USER = 10;
const DEFAULT_CLI_WRITE_SCOPE = "write";

// ---------------------------------------------------------------------------
// Zod schemas (one per sub-domain)
// ---------------------------------------------------------------------------

export const DevSettingsSchema = z.object({
  localMode: z.boolean(),
  debug: z.boolean(),
  visualTestMode: z.boolean(),
  allowLocalUrls: z.boolean(),
  authBypass: z.boolean(),
  authBypassInTests: z.boolean(),
  authBypassUserEmail: z.string().min(1),
  authBypassUserId: z.string().min(1),
  authBypassToken: z.string().min(1),
});

export const RuntimeSettingsSchema = z.object({
  appName: z.string().min(1).max(64),
  environment: z.string().min(1),
  sentryRelease: z.string().optional(),
  isTestEnv: z.boolean(),
});

export const ServiceUrlsSchema = z.object({
  siteUrl: z.string().url(),
  frontendDistDir: z.string(),
});

export const DatabaseSettingsSchema = z.object({
  url: z.string().optional(),
  maxPoolSize: z.number().int().positive(),
  applicationName: z.string(),
});

export const R2SettingsSchema = z.object({
  accountId: z.string().optional(),
  accessKeyId: z.string().optional(),
  secretAccessKey: z.string().optional(),
  bucketName: z.string().optional(),
  publicUrl: z.string().optional(),
  posterCdnPublicUrl: z.string().optional(),
});

export const EdgeCacheSettingsSchema = z.object({
  zoneId: z.string().optional(),
  apiToken: z.string().optional(),
});

export const GoogleSettingsSchema = z.object({
  placesApiKey: z.string().optional(),
  placesAutocompleteApiUrl: z.string().url(),
  placesDetailsApiUrlBase: z.string().url(),
  mapsSearchBaseUrl: z.string().url(),
});

export const HankoSettingsSchema = z.object({
  apiUrl: z.string().optional(),
  provider: z.string(),
});

export const MediaSettingsSchema = z.object({
  avatarBucketName: z.string(),
  avatarStoragePrefix: z.string(),
  draftsBucketName: z.string(),
  maxPosterMediaFiles: z.number().int().min(1).max(10),
  maxPosterVideoFiles: z.number().int().min(0).max(10),
  maxVideoUploadBytes: z.number().int().positive(),
  videoTranscodeMaxWidth: z.number().int().positive(),
  videoTranscodeMaxHeight: z.number().int().positive(),
  videoTranscodeCrf: z.number().int().min(0).max(51),
  videoTranscodePreset: z.string(),
  videoTranscodeAudioBitrate: z.string(),
  videoPosterFrameOffsetSeconds: z.number().nonnegative(),
  posterMediaPrefix: z.string(),
  ffmpegPath: z.string(),
  ffprobePath: z.string(),
  posterStorageDir: z.string(),
});

export const DedupeSettingsSchema = z.object({
  strongMatchThreshold: z.number().min(0).max(1),
  maxCandidates: z.number().int().min(1),
  dateWindowHours: z.number().int().min(0),
});

export const LocaleSettingsSchema = z.object({
  defaultTimezone: z.string(),
  defaultCurrency: z.string().length(3),
});

export const IngestionSettingsSchema = z.object({
  apiUrl: z.string().url(),
  pathPrefix: z.string(),
  unifiedPublicRuntime: z.boolean(),
});

export const McpSettingsSchema = z.object({
  // Domain-specific env (MCP tokens live in cli-token settings — not here).
  enabled: z.boolean(),
});

export const SentrySettingsSchema = z.object({
  dsn: z.string().optional(),
  environment: z.string(),
  release: z.string().optional(),
  tracesSampleRate: z.number().min(0).max(1),
  profilesSampleRate: z.number().min(0).max(1),
});

export const ReviewerSettingsSchema = z.object({
  allowedEmails: z.string().optional(),
});

export const CliSettingsSchema = z.object({
  tokenTtlDays: z.number().int().min(1),
  maxActiveTokensPerUser: z.number().int().min(1),
  writeScope: z.string().min(1),
  uploadAllowedEmails: z.string().optional(),
});

export const SecuritySettingsSchema = z.object({
  corsOrigins: z.array(z.string()),
});

export const SettingsSchema = z.object({
  runtime: RuntimeSettingsSchema,
  dev: DevSettingsSchema,
  services: ServiceUrlsSchema,
  db: DatabaseSettingsSchema,
  r2: R2SettingsSchema,
  edgeCache: EdgeCacheSettingsSchema,
  google: GoogleSettingsSchema,
  hanko: HankoSettingsSchema,
  media: MediaSettingsSchema,
  dedupe: DedupeSettingsSchema,
  locale: LocaleSettingsSchema,
  ingestion: IngestionSettingsSchema,
  mcp: McpSettingsSchema,
  sentry: SentrySettingsSchema,
  reviewer: ReviewerSettingsSchema,
  cli: CliSettingsSchema,
  security: SecuritySettingsSchema,
  observabilityProvider: z.enum(["sentry", "noop"]),
});

export type Settings = z.infer<typeof SettingsSchema>;

// ---------------------------------------------------------------------------
// Build raw object from process.env
// ---------------------------------------------------------------------------

function buildRaw(): unknown {
  const env = process.env;
  const environment = asRequiredString(env.ENVIRONMENT, DEFAULT_ENVIRONMENT);
  const localMode = asBool(env.LOCAL_MODE, false);
  const authBypass = asBool(env.AUTH_BYPASS, false);
  const siteUrl = asRequiredString(env.SITE_URL, DEFAULT_SITE_URL);
  const observabilityProvider = asRequiredString(
    env.OBSERVABILITY_PROVIDER,
    "sentry",
  );

  return {
    runtime: {
      appName: asRequiredString(env.APP_NAME, DEFAULT_APP_NAME),
      environment,
      sentryRelease: asOptionalString(env.SENTRY_RELEASE),
      isTestEnv: isTestEnv(),
    },
    dev: {
      localMode,
      debug: asBool(env.DEBUG, false),
      visualTestMode: asBool(env.VISUAL_TEST_MODE, false),
      allowLocalUrls: asBool(env.ALLOW_LOCAL_URLS, false),
      authBypass,
      authBypassInTests: asBool(env.AUTH_BYPASS_IN_TESTS, false),
      authBypassUserEmail: asRequiredString(
        env.AUTH_BYPASS_USER_EMAIL,
        DEFAULT_AUTH_BYPASS_USER_EMAIL,
      ),
      authBypassUserId: asRequiredString(
        env.AUTH_BYPASS_USER_ID,
        DEFAULT_AUTH_BYPASS_USER_ID,
      ),
      authBypassToken: asRequiredString(
        env.AUTH_BYPASS_TOKEN,
        DEFAULT_AUTH_BYPASS_TOKEN,
      ),
    },
    services: {
      siteUrl,
      frontendDistDir: asRequiredString(
        firstDefined("FRONTEND_DIST_DIR", "FRONTEND_DIST_PATH"),
        DEFAULT_FRONTEND_DIST_DIR,
      ),
    },
    db: {
      url: asOptionalString(env.DATABASE_URL),
      maxPoolSize: asInt(env.DATABASE_MAX_POOL_SIZE, 10),
      applicationName: asRequiredString(env.DATABASE_APPLICATION_NAME, "backend"),
    },
    r2: {
      accountId: asOptionalString(env.R2_ACCOUNT_ID),
      accessKeyId: asOptionalString(env.R2_ACCESS_KEY_ID),
      secretAccessKey: asOptionalString(env.R2_SECRET_ACCESS_KEY),
      bucketName: asOptionalString(env.R2_BUCKET_NAME),
      publicUrl: asOptionalString(env.R2_PUBLIC_URL),
      posterCdnPublicUrl: asOptionalString(env.POSTER_CDN_PUBLIC_URL),
    },
    edgeCache: {
      zoneId: asOptionalString(env.CLOUDFLARE_ZONE_ID),
      apiToken: asOptionalString(env.CLOUDFLARE_PURGE_TOKEN),
    },
    google: {
      placesApiKey: asOptionalString(env.GOOGLE_PLACES_API_KEY),
      placesAutocompleteApiUrl: asRequiredString(
        env.GOOGLE_PLACES_AUTOCOMPLETE_API_URL,
        DEFAULT_GOOGLE_PLACES_AUTOCOMPLETE_API_URL,
      ),
      placesDetailsApiUrlBase: asRequiredString(
        env.GOOGLE_PLACES_DETAILS_API_URL_BASE,
        DEFAULT_GOOGLE_PLACES_DETAILS_API_URL_BASE,
      ),
      mapsSearchBaseUrl: asRequiredString(
        env.GOOGLE_MAPS_SEARCH_BASE_URL,
        DEFAULT_GOOGLE_MAPS_SEARCH_BASE_URL,
      ),
    },
    hanko: {
      apiUrl: asOptionalString(env.HANKO_API_URL),
      provider: asRequiredString(env.AUTH_PROVIDER, "hanko"),
    },
    media: {
      avatarBucketName: asRequiredString(
        env.AVATAR_BUCKET_NAME,
        DEFAULT_AVATAR_BUCKET_NAME,
      ),
      avatarStoragePrefix: asRequiredString(
        env.AVATAR_STORAGE_PREFIX,
        DEFAULT_AVATAR_STORAGE_PREFIX,
      ),
      draftsBucketName: asRequiredString(
        env.DRAFTS_BUCKET_NAME,
        DEFAULT_DRAFTS_BUCKET_NAME,
      ),
      maxPosterMediaFiles: asInt(
        env.MAX_POSTER_MEDIA_FILES,
        DEFAULT_MAX_POSTER_MEDIA_FILES,
      ),
      maxPosterVideoFiles: asInt(
        env.MAX_POSTER_VIDEO_FILES,
        DEFAULT_MAX_POSTER_VIDEO_FILES,
      ),
      maxVideoUploadBytes: asInt(
        env.MAX_VIDEO_UPLOAD_BYTES,
        DEFAULT_MAX_VIDEO_UPLOAD_BYTES,
      ),
      videoTranscodeMaxWidth: asInt(
        env.VIDEO_TRANSCODE_MAX_WIDTH,
        DEFAULT_VIDEO_TRANSCODE_MAX_WIDTH,
      ),
      videoTranscodeMaxHeight: asInt(
        env.VIDEO_TRANSCODE_MAX_HEIGHT,
        DEFAULT_VIDEO_TRANSCODE_MAX_HEIGHT,
      ),
      videoTranscodeCrf: asInt(
        env.VIDEO_TRANSCODE_CRF,
        DEFAULT_VIDEO_TRANSCODE_CRF,
      ),
      videoTranscodePreset: asRequiredString(
        env.VIDEO_TRANSCODE_PRESET,
        DEFAULT_VIDEO_TRANSCODE_PRESET,
      ),
      videoTranscodeAudioBitrate: asRequiredString(
        env.VIDEO_TRANSCODE_AUDIO_BITRATE,
        DEFAULT_VIDEO_TRANSCODE_AUDIO_BITRATE,
      ),
      videoPosterFrameOffsetSeconds: asNumber(
        env.VIDEO_POSTER_FRAME_OFFSET_SECONDS,
        DEFAULT_VIDEO_POSTER_FRAME_OFFSET_SECONDS,
      ),
      posterMediaPrefix: asRequiredString(
        env.POSTER_MEDIA_PREFIX,
        DEFAULT_POSTER_MEDIA_PREFIX,
      ),
      ffmpegPath: asRequiredString(env.FFMPEG_PATH, DEFAULT_FFMPEG_PATH),
      ffprobePath: asRequiredString(env.FFPROBE_PATH, DEFAULT_FFPROBE_PATH),
      posterStorageDir: asRequiredString(
        firstDefined("POSTER_STORAGE_DIR", "STORAGE_DIR"),
        DEFAULT_POSTER_STORAGE_DIR,
      ),
    },
    dedupe: {
      strongMatchThreshold: asNumber(
        env.DEDUP_STRONG_MATCH_THRESHOLD,
        DEFAULT_DEDUP_STRONG_MATCH_THRESHOLD,
      ),
      maxCandidates: asInt(
        env.DEDUP_MAX_CANDIDATES,
        DEFAULT_DEDUP_MAX_CANDIDATES,
      ),
      dateWindowHours: asInt(
        env.DEDUP_DATE_WINDOW_HOURS,
        DEFAULT_DEDUP_DATE_WINDOW_HOURS,
      ),
    },
    locale: {
      defaultTimezone: asRequiredString(env.DEFAULT_TIMEZONE, DEFAULT_TIMEZONE),
      defaultCurrency: asRequiredString(env.DEFAULT_CURRENCY, DEFAULT_CURRENCY),
    },
    ingestion: {
      apiUrl: asRequiredString(env.INGESTION_API_URL, DEFAULT_INGESTION_API_URL),
      pathPrefix: asRequiredString(
        firstDefined("INGESTION_PATH_PREFIX", "INGESTION_PREFIX"),
        DEFAULT_INGESTION_PATH_PREFIX,
      ),
      unifiedPublicRuntime: asBool(env.UNIFIED_PUBLIC_RUNTIME, false),
    },
    mcp: {
      enabled: asBool(env.MCP_ENABLED, false),
    },
    sentry: {
      dsn: asOptionalString(env.SENTRY_DSN),
      environment,
      release: asOptionalString(
        env.SENTRY_RELEASE ?? env.RAILWAY_GIT_COMMIT_SHA,
      ),
      tracesSampleRate: asNumber(env.SENTRY_TRACES_SAMPLE_RATE, 0.1),
      profilesSampleRate: asNumber(env.SENTRY_PROFILES_SAMPLE_RATE, 0.1),
    },
    reviewer: {
      allowedEmails: asOptionalString(env.REVIEWER_ALLOWED_EMAILS),
    },
    cli: {
      tokenTtlDays: asInt(env.LP_CLI_TOKEN_TTL_DAYS, DEFAULT_CLI_TOKEN_TTL_DAYS),
      maxActiveTokensPerUser: asInt(
        env.LP_CLI_MAX_ACTIVE_TOKENS_PER_USER,
        DEFAULT_CLI_MAX_ACTIVE_TOKENS_PER_USER,
      ),
      writeScope: asRequiredString(
        env.LP_CLI_WRITE_SCOPE,
        DEFAULT_CLI_WRITE_SCOPE,
      ),
      uploadAllowedEmails: asOptionalString(env.UPLOAD_ALLOWED_EMAILS),
    },
    security: {
      corsOrigins: parseCsv(env.CORS_ORIGINS),
    },
    observabilityProvider,
  };
}

// ---------------------------------------------------------------------------
// Public API — lazy-cached loader
// ---------------------------------------------------------------------------

let cached: Settings | null = null;

/** Parse `process.env` into a typed settings object (no cache). */
export function loadSettings(): Settings {
  return SettingsSchema.parse(buildRaw());
}

/** Return cached settings, parsing `process.env` on first call. */
export function getSettings(): Settings {
  if (cached === null) {
    cached = loadSettings();
  }
  return cached;
}

/** Reset the cache (tests call this after mutating env). */
export function resetSettingsForTesting(): void {
  cached = null;
}
