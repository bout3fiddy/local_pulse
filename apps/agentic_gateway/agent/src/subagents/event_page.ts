import { generateObject } from 'ai';
import { z } from 'zod';

function norm(s: string): string {
  return (s || '').toLowerCase();
}

function contains(haystack: string, needle: string): boolean {
  const n = norm(needle).trim();
  if (!n) return false;
  return norm(haystack).includes(n);
}

export type CandidatePage = {
  url: string;
  excerpt?: string;
  extraction?: any;
};

export type PosterSignals = {
  eventTitle?: string;
  venueName?: string;
  city?: string;
  performers?: string[];
  dateHints?: string[]; // strings like '1 February 2026' or '2026-02-01'
};

export const EventPageSelectionSchema = z.object({
  event_page_url: z.string().url().nullable().default(null),
  ticketing_url: z.string().url().nullable().default(null),
  confidence: z.number().min(0).max(1).default(0.5),
  rationale: z.string().default(''),
  supporting_urls: z.array(z.string().url()).default([])
});

function scoreCandidate(c: CandidatePage, signals: PosterSignals): number {
  const excerpt = c.excerpt ?? '';
  let score = 0;
  if (signals.eventTitle && contains(excerpt, signals.eventTitle)) score += 5;
  if (signals.venueName && contains(excerpt, signals.venueName)) score += 4;
  if (signals.city && contains(excerpt, signals.city)) score += 2;
  for (const p of signals.performers ?? []) {
    if (contains(excerpt, p)) score += 2;
  }
  for (const d of signals.dateHints ?? []) {
    if (contains(excerpt, d)) score += 3;
  }
  // bonus: obvious ticket link present
  if (excerpt.match(/ticket|tickets|voorverkoop|buy tickets/i)) score += 2;
  return score;
}

export async function selectEventPage(opts: {
  model: any;
  candidates: CandidatePage[];
  signals: PosterSignals;
  maxConsider?: number;
}): Promise<z.infer<typeof EventPageSelectionSchema>> {
  const scored = opts.candidates
    .map((c) => ({ c, score: scoreCandidate(c, opts.signals) }))
    .sort((a, b) => b.score - a.score)
    .slice(0, opts.maxConsider ?? 8);

  const promptLines: string[] = [];
  promptLines.push('Select the SINGLE best canonical event page URL for this poster.');
  promptLines.push('Rules: prefer official venue/organizer pages over link aggregators.');
  promptLines.push('If no candidate is clearly an event page, return null.');
  promptLines.push('Also extract the ticketing URL if present (prefer direct ticket shop).');
  promptLines.push('---');
  promptLines.push('POSTER_SIGNALS:');
  promptLines.push(JSON.stringify(opts.signals, null, 2));
  promptLines.push('---');
  promptLines.push('CANDIDATES (sorted by heuristic score):');

  for (const { c, score } of scored) {
    promptLines.push(`URL: ${c.url}`);
    promptLines.push(`HEURISTIC_SCORE: ${score}`);
    if (c.excerpt) {
      promptLines.push('EXCERPT:');
      promptLines.push(c.excerpt.slice(0, 2500));
    }
    if (c.extraction) {
      promptLines.push('EXTRACTION_JSON:');
      promptLines.push(JSON.stringify(c.extraction, null, 2).slice(0, 2500));
    }
    promptLines.push('---');
  }

  const { object } = await generateObject({
    model: opts.model,
    schema: EventPageSelectionSchema,
    prompt: promptLines.join('\n')
  });

  return object;
}
