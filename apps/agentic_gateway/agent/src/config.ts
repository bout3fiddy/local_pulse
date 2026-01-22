export type Config = {
  adminEmail: string;
  claudeModel: string;
  tavilyApiKey?: string;
  googlePlacesApiKey?: string;
  moondreamEndpoint: string;
  maxCandidateUrls: number;
  maxScrapeUrls: number;
  runDirRoot: string;
};

export function loadConfig(): Config {
  const adminEmail = process.env.ADMIN_EMAIL?.trim();
  if (!adminEmail) {
    throw new Error('ADMIN_EMAIL is required (used to set posters.uploaded_by so you can edit in prod)');
  }

  return {
    adminEmail,
    claudeModel: process.env.CLAUDE_MODEL?.trim() || 'claude-opus-4-5',
    tavilyApiKey: process.env.TAVILY_API_KEY?.trim(),
    googlePlacesApiKey: process.env.GOOGLE_PLACES_API_KEY?.trim(),
    moondreamEndpoint: process.env.MOONDREAM_ENDPOINT?.trim() || 'http://localhost:2020/v1',
    maxCandidateUrls: Number(process.env.MAX_CANDIDATE_URLS || 15),
    maxScrapeUrls: Number(process.env.MAX_SCRAPE_URLS || 8),
    runDirRoot: process.env.AGENTIC_RUNS_DIR?.trim() || '.agentic_runs'
  };
}
