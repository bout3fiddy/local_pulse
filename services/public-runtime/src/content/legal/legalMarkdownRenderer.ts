import { Marked, type RendererObject, type Tokens } from 'marked';

/**
 * Renders a markdown string to HTML, wrapping each `## heading` and its
 * subsequent content in a `<section class="legal-section">` and applying
 * the design-system legal CSS classes to all elements.
 *
 * This is a pure function — no side effects, no DOM dependency.
 */
export function renderLegalMarkdown(markdown: string): string {
  // In marked v17 renderer methods receive full token objects and use
  // `this.parser` to recursively render child tokens.
  const renderer: Partial<RendererObject> = {
    heading(this: { parser: { parseInline(tokens: Tokens.Generic[]): string } }, token) {
      const text = this.parser.parseInline(token.tokens ?? []);
      if (token.depth === 2) {
        return `<h2 class="legal-heading">${text}</h2>`;
      }
      if (token.depth === 3) {
        return `<h3 class="legal-subheading">${text}</h3>`;
      }
      return `<h${token.depth}>${text}</h${token.depth}>`;
    },

    paragraph(this: { parser: { parseInline(tokens: Tokens.Generic[]): string } }, token) {
      const body = this.parser.parseInline(token.tokens ?? []);
      return `<p class="legal-text">${body}</p>\n`;
    },

    list(this: { listitem(token: Tokens.ListItem): string }, token) {
      const tag = token.ordered ? 'ol' : 'ul';
      const body = token.items.map((item) => this.listitem(item)).join('');
      return `<${tag} class="legal-list">${body}</${tag}>\n`;
    },

    listitem(
      this: {
        parser: {
          parse(tokens: Tokens.Generic[], top?: boolean): string;
          parseInline(tokens: Tokens.Generic[]): string;
        };
      },
      token,
    ) {
      let text = '';
      if (token.tokens) {
        text = this.parser.parse(token.tokens, !!token.loose);
        // Strip wrapping <p class="legal-text"> for tight list items
        if (!token.loose) {
          text = text.replace(/^<p class="legal-text">([\s\S]*)<\/p>\n?$/, '$1');
        }
      }
      return `<li>${text}</li>\n`;
    },

    link(this: { parser: { parseInline(tokens: Tokens.Generic[]): string } }, token) {
      const text = this.parser.parseInline(token.tokens ?? []);
      const isExternal = token.href.startsWith('http://') || token.href.startsWith('https://');
      const attrs = isExternal ? ' target="_blank" rel="noopener noreferrer"' : '';
      return `<a href="${token.href}" class="legal-link"${attrs}>${text}</a>`;
    },

    blockquote(
      this: { parser: { parse(tokens: Tokens.Generic[], top?: boolean): string } },
      token,
    ) {
      const body = this.parser.parse(token.tokens ?? []);
      return `<blockquote class="legal-text" style="font-style:italic;padding-left:1rem;border-left:2px solid var(--color-border)">${body}</blockquote>\n`;
    },
  };

  const instance = new Marked({ renderer, async: false });
  const rawHtml = instance.parse(markdown) as string;

  return wrapSections(rawHtml);
}

/**
 * Splits rendered HTML at every `<h2` boundary and wraps each group in
 * a `<section class="legal-section">`.
 */
function wrapSections(html: string): string {
  // Split on h2 headings while keeping the heading in the subsequent chunk
  const parts = html.split(/(?=<h2\b)/);

  return parts
    .map((part) => {
      const trimmed = part.trim();
      if (!trimmed) return '';
      // Only wrap chunks that start with an h2 (i.e. actual sections)
      if (trimmed.startsWith('<h2')) {
        return `<section class="legal-section">${trimmed}</section>`;
      }
      // Any preamble before the first h2 (shouldn't exist for our legal content)
      return trimmed;
    })
    .join('\n');
}
