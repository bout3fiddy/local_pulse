import type { ParsedDocument } from './types';
import { escapeHtml } from './utils';

export function parseDocument(markdown: string): ParsedDocument {
  const entityMarker = /^\s*##\s+Entity:\s*(.+?)\s*$/gim;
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

// Tag fields that should be rendered inline before the description
const INLINE_TAG_FIELDS = ['genre', 'category', 'tags', 'vibe', 'style', 'mood'];

export function injectInlineGenreTags(content: string): string {
  // Collect all tag values from metadata fields
  const allTags: string[] = [];

  for (const field of INLINE_TAG_FIELDS) {
    const pattern = new RegExp(`-\\s*\\*\\*${field}:\\*\\*\\s*([^\\n]+)`, 'gi');
    let match;
    while ((match = pattern.exec(content)) !== null) {
      const values = match[1].split(',').map(v => v.trim()).filter(Boolean);
      allTags.push(...values);
    }
  }

  if (allTags.length === 0) return content;

  // Build inline tag HTML
  const genreTags = allTags.map(g =>
    `<span class="expanded-genre-tag expanded-genre-inline">${escapeHtml(g.toLowerCase())}</span>`
  ).join('');

  // Remove the tag metadata lines from content so they don't render as marquee
  for (const field of INLINE_TAG_FIELDS) {
    const removePattern = new RegExp(`^-\\s*\\*\\*${field}:\\*\\*\\s*[^\\n]+\\n?`, 'gim');
    content = content.replace(removePattern, '');
  }

  // Inject tags before the first description paragraph
  const descMatch = content.match(/^(?!-|\*\*|#|===|\[)([A-Z][^#\n]+)/m);
  if (descMatch) {
    content = content.replace(descMatch[0], genreTags + ' ' + descMatch[0]);
  }

  return content;
}
