import { tavilySearch } from '../tools/tavily.js';
import { writeJson } from '../lib/files.js';

function parseArgs(argv: string[]): { query: string | null; out?: string; maxResults: number; searchDepth: 'basic' | 'advanced' } {
  let query: string | null = null;
  let out: string | undefined;
  let maxResults = 5;
  let searchDepth: 'basic' | 'advanced' = 'basic';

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
    if (arg === '--max-results' && argv[i + 1]) {
      maxResults = Number(argv[i + 1]);
      i += 1;
      continue;
    }
    if (arg === '--depth' && argv[i + 1]) {
      const depth = argv[i + 1];
      searchDepth = depth === 'advanced' ? 'advanced' : 'basic';
      i += 1;
      continue;
    }
    if (!arg.startsWith('-') && !query) {
      query = arg;
    }
  }

  return { query, out, maxResults, searchDepth };
}

async function main() {
  const { query, out, maxResults, searchDepth } = parseArgs(process.argv.slice(2));
  if (!query) {
    console.error('Usage: bun run tavily:search -- --query "<query>" [--out <path>] [--max-results 5] [--depth basic|advanced]');
    process.exit(2);
  }

  const apiKey = process.env.TAVILY_API_KEY?.trim();
  if (!apiKey) {
    throw new Error('TAVILY_API_KEY is required');
  }

  const result = await tavilySearch(apiKey, query, { maxResults, searchDepth, timeoutMs: 12_000 });

  if (out) {
    await writeJson(out, result);
  } else {
    console.log(JSON.stringify(result, null, 2));
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
