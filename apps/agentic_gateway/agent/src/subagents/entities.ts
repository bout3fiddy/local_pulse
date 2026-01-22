import { generateObject } from 'ai';
import { z } from 'zod';

import { tavilySearch } from '../tools/tavily.js';

export const EnrichedEntitySchema = z
  .object({
    name: z.string(),
    entity_type: z.string().default('artist'),
    confidence: z.number().min(0).max(1).default(0.7),
    importance_score: z.number().min(0).max(1).optional(),
    description: z.string().default(''),
    event_role: z.string().optional(),
    tags: z.array(z.string()).default([]),
    social_media: z.record(z.any()).default({}),
    spotify: z.record(z.any()).default({}),
    search_query: z.string().optional(),
    tavily: z.record(z.any()).optional(),
    enrichment_queries: z.record(z.any()).optional()
  })
  .passthrough();

export const EnrichedEntitiesSchema = z.array(EnrichedEntitySchema);

function entityName(e: any): string | null {
  if (!e) return null;
  if (typeof e === 'string') return e.trim();
  if (typeof e.name === 'string') return e.name.trim();
  return null;
}

export async function enrichEntities(opts: {
  model: any;
  baseEntities: any[];
  tavilyApiKey?: string;
  localeHint?: string; // e.g. 'Amsterdam'
  maxEntities?: number;
}): Promise<z.infer<typeof EnrichedEntitiesSchema>> {
  const names = opts.baseEntities
    .map(entityName)
    .filter((n): n is string => !!n)
    .slice(0, opts.maxEntities ?? 10);

  // No entities → nothing to do
  if (names.length === 0) return [];

  const research: Record<string, any> = {};
  const queries: Record<string, any> = {};

  if (opts.tavilyApiKey) {
    const safeSearch = async (query: string) => {
      try {
        return await tavilySearch(opts.tavilyApiKey as string, query, { maxResults: 5, searchDepth: 'basic', timeoutMs: 12_000 });
      } catch (e) {
        return { query, results: [], raw: { error: String(e) } };
      }
    };

    for (const name of names) {
      const qSpotify = `site:open.spotify.com/artist ${name}`;
      const qInsta = `site:instagram.com ${name}`;
      const qBio = `${name} DJ producer ${opts.localeHint ?? ''}`.trim();

      queries[name] = { spotify: qSpotify, instagram: qInsta, bio: qBio };

      const [spotify, instagram, bio] = await Promise.all([
        safeSearch(qSpotify),
        safeSearch(qInsta),
        safeSearch(qBio)
      ]);

      research[name] = { spotify, instagram, bio };
    }
  }

  const promptLines: string[] = [];
  promptLines.push('You are an entity enrichment agent for an events database.');
  promptLines.push('Goal: for each entity name, output a normalized record with:');
  promptLines.push('- name');
  promptLines.push('- entity_type (artist)');
  promptLines.push('- short factual description (2-6 sentences)');
  promptLines.push('- tags (genre, vibe keywords if confident)');
  promptLines.push('- social_media.instagram (full URL if known)');
  promptLines.push('- spotify.url (full artist URL if known)');
  promptLines.push('Constraints:');
  promptLines.push('- Prefer official/primary sources.');
  promptLines.push('- If you cannot verify a URL, omit it.');
  promptLines.push('- Do NOT hallucinate releases/discographies.');
  promptLines.push('- Keep descriptions aligned with electronic music context if applicable.');
  promptLines.push('---');
  promptLines.push('ENTITY_NAMES:');
  promptLines.push(JSON.stringify(names, null, 2));
  promptLines.push('---');
  promptLines.push('TAVILY_RESEARCH (may be empty if no API key):');
  promptLines.push(JSON.stringify(research, null, 2).slice(0, 18000));

  const { object } = await generateObject({
    model: opts.model,
    schema: EnrichedEntitiesSchema,
    prompt: promptLines.join('\n')
  });

  // Attach research blob for traceability (optional)
  return object.map((e) => ({
    ...e,
    tavily: e.tavily ?? (research[e.name] ? research[e.name] : undefined),
    enrichment_queries: e.enrichment_queries ?? (queries[e.name] ? queries[e.name] : undefined)
  }));
}
