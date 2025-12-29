import type { ParsedDocument } from './types';
import { escapeHtml } from './utils';

export function parseDocument(markdown: string): ParsedDocument {
  const entityMarker = /^=== ENTITY: (.+?) ===/gm;
  const parts = markdown.split(entityMarker);

  const main = parts[0].trim();
  const entities: ParsedDocument['entities'] = [];

  for (let i = 1; i < parts.length; i += 2) {
    const name = parts[i]?.trim();
    const content = (parts[i + 1] || '').trim();
    if (name && content) {
      entities.push({ name, content });
    }
  }

  return { main, entities };
}

export function isVenueEntity(content: string): boolean {
  const typeMatch = content.match(/\*\*Type:\*\*\s*(\w+)/i);
  return typeMatch ? typeMatch[1].toLowerCase() === 'venue' : false;
}

export function extractOrigin(content: string): string | null {
  const originMatch = content.match(/\*\*Origin:\*\*\s*([^\n]+)/i);
  return originMatch ? originMatch[1].trim() : null;
}

export function injectInlineGenreTags(content: string): string {
  const genreMatch = content.match(/\*\*Genre:\*\*\s*([^\n]+)/i);
  if (!genreMatch) return content;

  const genres = genreMatch[1].split(',').map(g => g.trim()).filter(Boolean);
  if (genres.length === 0) return content;

  const genreTags = genres.map(g =>
    `<span class="expanded-genre-tag expanded-genre-inline">${escapeHtml(g.toLowerCase())}</span>`
  ).join('');

  const descMatch = content.match(/^(?!-|\*\*|#|===|\[)([A-Z][^#\n]+)/m);
  if (descMatch) {
    content = content.replace(descMatch[0], genreTags + ' ' + descMatch[0]);
  }

  return content;
}
