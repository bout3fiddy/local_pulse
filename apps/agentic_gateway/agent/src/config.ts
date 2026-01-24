export type Config = {
  adminEmail: string;
  geminiApiKey?: string;
  geminiModel: string;
  maxScrapeUrls: number;
  runDirRoot: string;
  defaultRegion: string;
  visionMaxTokens?: number;
  compilerMaxTokens?: number;
};

export function loadConfig(opts: { requireGemini?: boolean } = {}): Config {
  const adminEmail = process.env.ADMIN_EMAIL?.trim();
  if (!adminEmail) {
    throw new Error('ADMIN_EMAIL is required (used to set posters.uploaded_by so you can edit in prod)');
  }

  const geminiApiKey = process.env.GEMINI_API_KEY?.trim();
  if (opts.requireGemini !== false && !geminiApiKey) {
    throw new Error('GEMINI_API_KEY is required for Gemini Interactions API');
  }

  return {
    adminEmail,
    geminiApiKey,
    geminiModel: process.env.GEMINI_MODEL?.trim() || 'gemini-3-flash-preview',
    maxScrapeUrls: Number(process.env.MAX_SCRAPE_URLS || 8),
    runDirRoot: process.env.AGENTIC_RUNS_DIR?.trim() || '.agentic_runs',
    defaultRegion: process.env.DEFAULT_REGION?.trim() || 'unknown',
    visionMaxTokens: process.env.VISION_MAX_TOKENS ? Number(process.env.VISION_MAX_TOKENS) : undefined,
    compilerMaxTokens: process.env.COMPILER_MAX_TOKENS ? Number(process.env.COMPILER_MAX_TOKENS) : undefined
  };
}
