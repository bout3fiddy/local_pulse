import { loadVisionPromptTemplate } from './prompts.js';

const DEFAULT_EVENT_TYPES = 'music, art, activism, educational, general';
const ENTITY_TYPES_LIST = ['musical_performer', 'visual_artist', 'venue', 'organization', 'event'].join(', ');

function buildExistingTypes(existingEventTypes?: string[] | null): string {
  if (!existingEventTypes || existingEventTypes.length === 0) return DEFAULT_EVENT_TYPES;
  return [...existingEventTypes].sort().join(', ');
}

function buildContextSection(contextDoc?: string | null, locationHint?: string | null, extraContext?: string | null): string {
  const parts: string[] = [];
  if (contextDoc) {
    parts.push(`FROM WEBSITE:\n${contextDoc.slice(0, 2000)}`);
  }
  if (locationHint) {
    parts.push(`LOCATION HINT: ${locationHint}`);
  }
  if (extraContext) {
    parts.push(`EXTRA INFO: ${extraContext}`);
  }

  if (parts.length === 0) return '';
  return `\nADDITIONAL CONTEXT (use to improve accuracy):\n${parts.join('\n')}\n\n`;
}

function formatCurrentDate(date?: Date): string {
  const d = date ?? new Date();
  return d.toLocaleDateString('en-US', {
    weekday: 'long',
    month: 'long',
    day: '2-digit',
    year: 'numeric'
  });
}

export async function buildVisionPrompt(opts: {
  contextDoc?: string | null;
  locationHint?: string | null;
  extraContext?: string | null;
  existingEventTypes?: string[] | null;
  currentDate?: Date;
}): Promise<string> {
  const template = await loadVisionPromptTemplate();
  const existingTypesStr = buildExistingTypes(opts.existingEventTypes ?? undefined);
  const contextSection = buildContextSection(opts.contextDoc ?? '', opts.locationHint ?? '', opts.extraContext ?? '');
  const currentDate = formatCurrentDate(opts.currentDate);

  return template
    .replace(/<<CONTEXT_SECTION>>/g, contextSection)
    .replace(/<<CURRENT_DATE>>/g, currentDate)
    .replace(/<<ENTITY_TYPES_LIST>>/g, ENTITY_TYPES_LIST)
    .replace(/<<EXISTING_TYPES_STR>>/g, existingTypesStr);
}
