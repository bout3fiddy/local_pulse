import { generateObject } from 'ai';
import { readFile } from 'node:fs/promises';
import { extname } from 'node:path';
import { z } from 'zod';

import { VisionNormalizedSchema } from '../schemas/vision.js';
import { loadVisionPromptTemplate } from '../lib/prompts.js';

export type VisionInputs = {
  imagePath: string;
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

  const contextLines: string[] = ['POSTER_IMAGE: provided below'];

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
    `IMPORTANT: You are given the poster image. Extract text, dates, venue, performers, and URLs directly from the image.\n` +
    `If something is missing or illegible, leave it blank/unknown rather than hallucinating.\n\n` +
    template
      .replace(/<<CONTEXT_SECTION>>/g, contextSection)
      .replace(/<<CURRENT_DATE>>/g, currentDate)
      .replace(/<<ENTITY_TYPES_LIST>>/g, entityTypes)
      .replace(/<<EXISTING_TYPES_STR>>/g, existingTypes);

  const imageBytes = await readFile(opts.inputs.imagePath);
  const ext = extname(opts.inputs.imagePath).toLowerCase();
  const mimeType =
    ext === '.png'
      ? 'image/png'
      : ext === '.webp'
        ? 'image/webp'
        : ext === '.gif'
          ? 'image/gif'
          : ext === '.tif' || ext === '.tiff'
            ? 'image/tiff'
            : ext === '.heic'
              ? 'image/heic'
              : ext === '.heif'
                ? 'image/heif'
                : 'image/jpeg';

  const { object } = await generateObject({
    model: opts.model,
    schema: VisionNormalizedSchema,
    messages: [
      {
        role: 'user',
        content: [
          { type: 'text', text: prompt },
          { type: 'image', image: imageBytes, mimeType }
        ]
      }
    ] as any
  });

  return object;
}
