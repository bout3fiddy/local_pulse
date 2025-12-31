import type { Tokens, Renderer } from 'marked';

const KEY_VALUE_PATTERN = /^([^:]{1,40}):\s*(.+)$/;
const EXTERNAL_LINK_REL = 'noopener noreferrer nofollow';

function escapeHtml(input: string): string {
  return input
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');
}

function sanitizeUrl(url: string): string {
  try {
    const parsed = new URL(url);
    if (parsed.protocol === 'http:' || parsed.protocol === 'https:') return parsed.toString();
    return '#';
  } catch {
    return '#';
  }
}

function toAnchorId(input: string): string {
  return input
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '');
}

function isTagKey(keyLower: string): boolean {
  return ['genre', 'genres', 'tags', 'type', 'vibe'].includes(keyLower);
}

function renderTags(value: string, keyLower: string): string {
  const parts = value
    .split(',')
    .map(v => v.trim())
    .filter(Boolean);

  return parts
    .map(tag => {
      const safe = escapeHtml(tag.toUpperCase());
      return `<span class="pulse-tag pulse-tag--${escapeHtml(keyLower)}">${safe}</span>`;
    })
    .join(' ');
}

export function createRenderer(): Partial<Renderer> {
  return {
    heading(this: { parser: { parseInline: (tokens: Tokens.Generic[]) => string } }, token: Tokens.Heading): string {
      const content = this.parser.parseInline(token.tokens);

      if (token.depth === 1) {
        return `<h2 class="pulse-h1">${content}</h2>`;
      }

      if (token.depth === 2) {
        return `<span class="pulse-h2">[ ${content.toUpperCase()} ]</span>`;
      }

      if (token.depth === 3) {
        return `<h3 class="pulse-h3">${content}</h3>`;
      }

      return `<h${token.depth}>${content}</h${token.depth}>`;
    },

    paragraph(this: { parser: { parseInline: (tokens: Tokens.Generic[]) => string } }, token: Tokens.Paragraph): string {
      const trimmed = token.text.trim();
      const bareUrlPattern = /^https?:\/\/[^\s]+$/;
      if (bareUrlPattern.test(trimmed)) {
        const safeUrl = sanitizeUrl(trimmed);
        return `<p class="pulse-paragraph"><a class="pulse-link" href="${escapeHtml(safeUrl)}" target="_blank" rel="${EXTERNAL_LINK_REL}">${escapeHtml(trimmed)}</a></p>`;
      }

      const content = this.parser.parseInline(token.tokens);
      return `<p class="pulse-paragraph">${content}</p>`;
    },

    list(this: { parser: { parseInline: (tokens: Tokens.Generic[]) => string } }, token: Tokens.List): string {
      const parseInline = this.parser.parseInline.bind(this.parser);
      const { ordered, items } = token;

      const hasKeyValue = items.some(item => KEY_VALUE_PATTERN.test((item.text || '').trim()));
      if (hasKeyValue) {
        let html = '<div class="pulse-info-table">';

        items.forEach(item => {
          const text = (item.text || '').trim();
          const match = text.match(KEY_VALUE_PATTERN);

          if (!match) {
            const processed = item.tokens ? parseInline(item.tokens) : escapeHtml(text);
            html += `<div class="pulse-info-free">${processed}</div>`;
            return;
          }

          const [, key, value] = match;
          const keyLower = key.toLowerCase().trim();

          if (isTagKey(keyLower)) {
            html += `
              <div class="pulse-info-row" data-field="${escapeHtml(keyLower)}">
                <span class="pulse-info-key">${escapeHtml(key.toUpperCase())}</span>
                <span class="pulse-info-val">${renderTags(value, keyLower)}</span>
              </div>
            `.trim();
            return;
          }

          const processedValue = item.tokens ? parseInline(item.tokens) : escapeHtml(value);
          html += `
            <div class="pulse-info-row" data-field="${escapeHtml(keyLower)}">
              <span class="pulse-info-key">${escapeHtml(key.toUpperCase())}</span>
              <span class="pulse-info-val">${processedValue}</span>
            </div>
          `.trim();
        });

        html += '</div>';
        return html;
      }

      const tag = ordered ? 'ol' : 'ul';
      const listClass = ordered ? 'pulse-list pulse-list--ordered' : 'pulse-list';

      const itemsHtml = items
        .map(item => {
          const content = item.tokens ? parseInline(item.tokens) : escapeHtml(item.text || '');
          return `<li class="pulse-list-item">${content}</li>`;
        })
        .join('');

      return `<${tag} class="${listClass}">${itemsHtml}</${tag}>`;
    },

    link(this: { parser: { parseInline: (tokens: Tokens.Generic[]) => string } }, token: Tokens.Link): string {
      const text = token.tokens ? this.parser.parseInline(token.tokens) : escapeHtml(token.text);
      const href = token.href || '';

      if (href.startsWith('@')) {
        const entityType = href.slice(1);
        const anchorId = toAnchorId(token.text);

        return `<a href="#entity-${escapeHtml(anchorId)}" class="pulse-entity-ref" data-entity-type="${escapeHtml(entityType)}" data-entity-name="${escapeHtml(token.text)}">${text}</a>`;
      }

      const safe = sanitizeUrl(href);
      return `<a class="pulse-link" href="${escapeHtml(safe)}" target="_blank" rel="${EXTERNAL_LINK_REL}">${text}</a>`;
    },

    strong(this: { parser: { parseInline: (tokens: Tokens.Generic[]) => string } }, token: Tokens.Strong): string {
      const content = token.tokens ? this.parser.parseInline(token.tokens) : escapeHtml(token.text);
      return `<span class="pulse-inline-tag">${content}</span>`;
    },

    em(this: { parser: { parseInline: (tokens: Tokens.Generic[]) => string } }, token: Tokens.Em): string {
      const content = token.tokens ? this.parser.parseInline(token.tokens) : escapeHtml(token.text);
      return `<span class="pulse-inline-italic">${content}</span>`;
    },

    codespan({ text }: Tokens.Codespan): string {
      return `<code class="pulse-code">${escapeHtml(text)}</code>`;
    },

    code({ text }: Tokens.Code): string {
      return `<pre class="pulse-pre"><code>${escapeHtml(text)}</code></pre>`;
    },

    hr(): string {
      return '<hr class="pulse-hr">';
    },
  };
}
