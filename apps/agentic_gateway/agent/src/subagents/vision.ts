import { generateObject } from 'ai';
import { z } from 'zod';

import { VisionNormalizedSchema } from '../schemas/vision.js';
import { loadVisionPromptTemplate } from '../lib/prompts.js';

export type VisionInputs = {
  moondream: any;
  qrUrl?: string | null;
  scrapedSummaries?: Array<{ url: string; excerpt: string }>;
};

export async function runVisionNormalizer(opts: {
  model: any;
  inputs: VisionInputs;
}): Promise<z.infer<typeof VisionNormalizedSchema>> {
  const template = await loadVisionPromptTemplate();
  const currentDate = new Date().toLocaleDateString('en-US', {
    weekday: 'long',
    month: 'long',
    day: '2-digit',
    year: 'numeric'
  });
  const entityTypes = ['musical_performer', 'visual_artist', 'venue', 'organization', 'event'].join(', ');
  const existingTypes = 'music, art, activism, educational, general';

  const contextLines: string[] = [];
  if (opts.inputs.qrUrl) {
    contextLines.push(`WEBSITE_URL: ${opts.inputs.qrUrl}`);
  }
  contextLines.push('---\nMOONDREAM_EXTRACT (local vision):');
  contextLines.push(JSON.stringify(opts.inputs.moondream, null, 2));

  if (opts.inputs.scrapedSummaries && opts.inputs.scrapedSummaries.length > 0) {
    contextLines.push('---\nSCRAPED_URL_EXCERPTS:');
    for (const s of opts.inputs.scrapedSummaries.slice(0, 5)) {
      contextLines.push(`URL: ${s.url}`);
      contextLines.push(s.excerpt.slice(0, 3000));
      contextLines.push('---');
    }
  }

  const contextSection = contextLines.join('\n');

  const prompt =
    `IMPORTANT: You do NOT see the poster image. You only have OCR/transcription and extracted hints from a local vision model (Moondream).\n` +
    `Treat that as the source of truth. If something is missing, leave it blank/unknown rather than hallucinating.\n\n` +
    template
      .replace(/<<CONTEXT_SECTION>>/g, contextSection)
      .replace(/<<CURRENT_DATE>>/g, currentDate)
      .replace(/<<ENTITY_TYPES_LIST>>/g, entityTypes)
      .replace(/<<EXISTING_TYPES_STR>>/g, existingTypes);

  const { object } = await generateObject({
    model: opts.model,
    schema: VisionNormalizedSchema,
    prompt
  });

  return object;
}
