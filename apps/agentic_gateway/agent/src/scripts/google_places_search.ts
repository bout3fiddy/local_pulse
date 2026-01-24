import { googlePlacesSearchText } from '../tools/google_places.js';
import { writeJson } from '../lib/files.js';

function parseArgs(argv: string[]): {
  query: string | null;
  out?: string;
  pageSize: number;
  regionCode?: string;
  languageCode?: string;
} {
  let query: string | null = null;
  let out: string | undefined;
  let pageSize = 5;
  let regionCode: string | undefined;
  let languageCode: string | undefined;

  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === '--query' && argv[i + 1]) {
      query = argv[i + 1];
      i += 1;
      continue;
    }
    if (arg === '--out' && argv[i + 1]) {
      out = argv[i + 1];
      i += 1;
      continue;
    }
    if (arg === '--page-size' && argv[i + 1]) {
      pageSize = Number(argv[i + 1]);
      i += 1;
      continue;
    }
    if (arg === '--region' && argv[i + 1]) {
      regionCode = argv[i + 1];
      i += 1;
      continue;
    }
    if (arg === '--language' && argv[i + 1]) {
      languageCode = argv[i + 1];
      i += 1;
      continue;
    }
    if (!arg.startsWith('-') && !query) {
      query = arg;
    }
  }

  return { query, out, pageSize, regionCode, languageCode };
}

async function main() {
  const { query, out, pageSize, regionCode, languageCode } = parseArgs(process.argv.slice(2));
  if (!query) {
    console.error('Usage: bun run google-places:search -- --query "<query>" [--out <path>]');
    process.exit(2);
  }

  const apiKey = process.env.GOOGLE_PLACES_API_KEY?.trim();
  if (!apiKey) {
    throw new Error('GOOGLE_PLACES_API_KEY is required');
  }

  const results = await googlePlacesSearchText(apiKey, query, {
    pageSize,
    regionCode,
    languageCode,
    timeoutMs: 12_000
  });

  const payload = { query, results };
  if (out) {
    await writeJson(out, payload);
  } else {
    console.log(JSON.stringify(payload, null, 2));
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
