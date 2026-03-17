import type { Entity } from '@/types/event';
import { stripMarkdownForPlainText } from './eventPageRichText';

/** Check if a description is just raw social media handles/metadata, not real content. */
export function isRawSocialMetadata(desc: string): boolean {
  if (/^(instagram:|spotify:|soundcloud:|twitter:|facebook:|managed by)/i.test(desc.trim())) return true;
  const handleCount = (desc.match(/@\w+/g) || []).length;
  if (handleCount >= 2 && desc.length < 200) return true;
  return false;
}

/**
 * Extract description paragraphs for a named entity from the compiled pulse script.
 * Looks for `## Entity: {name}` sections and returns the prose paragraphs within.
 */
export function extractEntityDescriptionFromScript(script: string | null | undefined, entityName: string): string | null {
  if (!script) return null;

  const escapedName = entityName.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const sectionRe = new RegExp(`^##\\s+Entity:\\s*${escapedName}\\s*$`, 'im');
  const match = sectionRe.exec(script);
  if (!match) return null;

  const startIdx = match.index + match[0].length;
  const nextSection = script.slice(startIdx).search(/^##\s+/m);
  const sectionContent = nextSection > 0
    ? script.slice(startIdx, startIdx + nextSection)
    : script.slice(startIdx);

  const paragraphs: string[] = [];
  for (const line of sectionContent.split('\n')) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    if (trimmed.startsWith('#')) continue;
    if (trimmed.startsWith('-') && trimmed.includes('**')) continue;
    if (/^\*\*[^*]+:\*\*/.test(trimmed)) continue;
    if (/^\[.*\]\(.*\)$/.test(trimmed)) continue;
    if (/^https?:\/\/\S+$/.test(trimmed)) continue;
    if (trimmed.length < 20) continue;
    paragraphs.push(stripMarkdownForPlainText(trimmed));
  }

  return paragraphs.length > 0 ? paragraphs.join('\n\n') : null;
}

/**
 * Single source-of-truth resolver for entity display descriptions.
 * Used by both collapsed EntityRow and expanded EntitySheet so the same
 * entity never shows conflicting copy on the same page.
 *
 * Precedence:
 * 1. Persisted entity.description (if not raw social metadata)
 * 2. Event-scoped copy extracted from the poster's compiled_pulse_script
 * 3. SoundCloud description
 * 4. Spotify genres as a short bio line
 */
export function resolveEntityDescription(entity: Entity, pulseScript: string | null | undefined): string | null {
  const d = entity.description;
  if (d && !isRawSocialMetadata(d)) return d;
  const scriptDesc = extractEntityDescriptionFromScript(pulseScript, entity.name);
  if (scriptDesc) return scriptDesc;
  const scDesc = entity.soundcloud?.description;
  if (scDesc && typeof scDesc === 'string' && scDesc.length > 10 && !isRawSocialMetadata(scDesc)) return scDesc;
  const genres = entity.spotify?.genres;
  if (genres && genres.length > 0) return genres.slice(0, 3).join(', ');
  return null;
}
