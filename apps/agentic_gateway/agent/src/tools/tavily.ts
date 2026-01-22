export type TavilyResult = {
  url: string;
  title?: string;
  content?: string;
  score?: number;
  published_date?: string;
};

export async function tavilySearch(
  apiKey: string,
  query: string,
  opts: {
    maxResults?: number;
    searchDepth?: 'basic' | 'advanced';
    topic?: 'general' | 'news' | 'finance';
    includeRawContent?: boolean | 'markdown' | 'text';
    includeAnswer?: boolean | 'basic' | 'advanced';
    includeImages?: boolean;
    timeRange?: 'day' | 'week' | 'month' | 'year' | 'd' | 'w' | 'm' | 'y';
    includeDomains?: string[];
    excludeDomains?: string[];
    timeoutMs?: number;
  } = {}
): Promise<{ query: string; results: TavilyResult[]; raw: any }> {
  const body: any = {
    api_key: apiKey,
    query,
    max_results: opts.maxResults ?? 8,
    search_depth: opts.searchDepth ?? 'basic',
    topic: opts.topic ?? 'general',
    include_raw_content: opts.includeRawContent ?? false,
    include_answer: opts.includeAnswer ?? false,
    include_images: opts.includeImages ?? false
  };

  if (opts.timeRange) body.time_range = opts.timeRange;
  if (opts.includeDomains?.length) body.include_domains = opts.includeDomains;
  if (opts.excludeDomains?.length) body.exclude_domains = opts.excludeDomains;

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), opts.timeoutMs ?? 12_000);
  let resp: Response;
  try {
    resp = await fetch('https://api.tavily.com/search', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(body),
      signal: controller.signal
    });
  } finally {
    clearTimeout(timeout);
  }

  if (!resp.ok) {
    const txt = await resp.text();
    throw new Error(`Tavily /search failed: ${resp.status} ${resp.statusText}\n${txt}`);
  }

  const json = await resp.json();
  const results = Array.isArray(json?.results) ? json.results : [];

  const mapped: TavilyResult[] = results.map((r: any) => ({
    url: String(r?.url || ''),
    title: r?.title ? String(r.title) : undefined,
    content: r?.content ? String(r.content) : undefined,
    score: typeof r?.score === 'number' ? r.score : undefined,
    published_date: r?.published_date ? String(r.published_date) : undefined
  }));

  return { query, results: mapped, raw: json };
}

export function dedupeUrls(urls: string[]): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const u of urls) {
    const k = u.trim();
    if (!k) continue;
    const kk = k.toLowerCase();
    if (seen.has(kk)) continue;
    seen.add(kk);
    out.push(k);
  }
  return out;
}
