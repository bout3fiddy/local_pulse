import { readFileSync } from 'node:fs';

export type IngestArgs = {
  imagePath: string | null;
  adminEmail?: string;
  runId?: string;
  userProvidedUrls?: string[];
  locationHint?: string;
  extraContext?: string;
  ticketingUrl?: string;
  venuePlaceId?: string;
};

export function parseUserUrls(value?: string): string[] | undefined {
  if (!value) return undefined;
  try {
    const raw = readFileSync(value, 'utf8');
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed)) {
      const items = parsed.map((item) => String(item ?? '').trim()).filter(Boolean);
      return items.length > 0 ? items : undefined;
    }
  } catch {
    // fall back to comma-separated list
  }
  const items = value
    .split(',')
    .map((part) => part.trim())
    .filter(Boolean);
  return items.length > 0 ? items : undefined;
}

export function parseIngestArgs(argv: string[], opts: { allowRunId?: boolean } = {}): IngestArgs {
  let imagePath: string | null = null;
  let adminEmail: string | undefined;
  let runId: string | undefined;
  let userProvidedUrls: string[] | undefined;
  let locationHint: string | undefined;
  let extraContext: string | undefined;
  let ticketingUrl: string | undefined;
  let venuePlaceId: string | undefined;

  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === '--image' && argv[i + 1]) {
      imagePath = argv[i + 1];
      i += 1;
      continue;
    }
    if (arg === '--admin-email' && argv[i + 1]) {
      adminEmail = argv[i + 1];
      i += 1;
      continue;
    }
    if (arg === '--user-urls' && argv[i + 1]) {
      userProvidedUrls = parseUserUrls(argv[i + 1]);
      i += 1;
      continue;
    }
    if (arg === '--location-hint' && argv[i + 1]) {
      locationHint = argv[i + 1];
      i += 1;
      continue;
    }
    if (arg === '--extra-context' && argv[i + 1]) {
      extraContext = argv[i + 1];
      i += 1;
      continue;
    }
    if (arg === '--ticketing-url' && argv[i + 1]) {
      ticketingUrl = argv[i + 1];
      i += 1;
      continue;
    }
    if (arg === '--venue-place-id' && argv[i + 1]) {
      venuePlaceId = argv[i + 1];
      i += 1;
      continue;
    }
    if ((arg === '--run-id' || arg === '--run') && opts.allowRunId && argv[i + 1]) {
      runId = argv[i + 1];
      i += 1;
      continue;
    }
    if (!arg.startsWith('-') && !imagePath) {
      imagePath = arg;
    }
  }

  return {
    imagePath,
    adminEmail,
    runId,
    userProvidedUrls,
    locationHint,
    extraContext,
    ticketingUrl,
    venuePlaceId
  };
}
