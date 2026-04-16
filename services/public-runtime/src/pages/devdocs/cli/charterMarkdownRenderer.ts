import { Marked, type RendererObject, type Tokens } from "marked";

/**
 * Renders draft-quality.md into HTML for the /dev Charter tab. Mirrors
 * `legalMarkdownRenderer.ts`; diverges in CSS classes and the h1 drop
 * (the charter file's single h1 is rendered by the page header instead).
 */
const renderer: Partial<RendererObject> = {
    heading(
      this: { parser: { parseInline(tokens: Tokens.Generic[]): string } },
      token,
    ) {
      const inner = this.parser.parseInline(token.tokens ?? []);
      if (token.depth === 1) return "";
      if (token.depth === 2) {
        const slug = slugify(textOf(token));
        return `<h2 id="${slug}" class="charter-heading">${capitalizeFirst(inner)}</h2>`;
      }
      if (token.depth === 3) {
        return `<h3 class="charter-subheading">${capitalizeFirst(inner)}</h3>`;
      }
      return `<h${token.depth}>${inner}</h${token.depth}>`;
    },

    paragraph(
      this: { parser: { parseInline(tokens: Tokens.Generic[]): string } },
      token,
    ) {
      const body = this.parser.parseInline(token.tokens ?? []);
      return `<p class="charter-text">${body}</p>\n`;
    },

    list(this: { listitem(token: Tokens.ListItem): string }, token) {
      const tag = token.ordered ? "ol" : "ul";
      const body = token.items.map((item) => this.listitem(item)).join("");
      return `<${tag} class="charter-list">${body}</${tag}>\n`;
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
      let text = "";
      if (token.tokens) {
        text = this.parser.parse(token.tokens, !!token.loose);
        if (!token.loose) {
          text = text.replace(/^<p class="charter-text">([\s\S]*)<\/p>\n?$/, "$1");
        }
      }
      return `<li>${text}</li>\n`;
    },

    blockquote(
      this: { parser: { parse(tokens: Tokens.Generic[], top?: boolean): string } },
      token,
    ) {
      const body = this.parser.parse(token.tokens ?? []);
      return `<blockquote class="charter-blockquote">${body}</blockquote>\n`;
    },

    code(token) {
      // Code blocks in the charter are short JSON/example snippets — no syntax
      // highlighting needed; preserve whitespace.
      return `<pre class="charter-code"><code>${escapeHtml(token.text)}</code></pre>\n`;
    },

    codespan(token) {
      return `<code class="charter-inline-code">${escapeHtml(token.text)}</code>`;
    },

    table(
      this: {
        parser: {
          parseInline(tokens: Tokens.Generic[]): string;
        };
      },
      token,
    ) {
      const header = token.header
        .map(
          (cell: Tokens.TableCell) =>
            `<th>${this.parser.parseInline(cell.tokens ?? [])}</th>`,
        )
        .join("");
      const rows = token.rows
        .map(
          (row: Tokens.TableCell[]) =>
            `<tr>${row
              .map((cell) => `<td>${this.parser.parseInline(cell.tokens ?? [])}</td>`)
              .join("")}</tr>`,
        )
        .join("");
      return `<table class="charter-table"><thead><tr>${header}</tr></thead><tbody>${rows}</tbody></table>\n`;
    },
};

const markedInstance = new Marked({ renderer, async: false });

export function renderCharterMarkdown(markdown: string): string {
  return markedInstance.parse(markdown) as string;
}

function textOf(token: Tokens.Generic): string {
  const tokens = (token as { tokens?: Tokens.Generic[] }).tokens ?? [];
  return tokens.map((t) => (t as { raw?: string; text?: string }).text ?? (t as { raw?: string }).raw ?? "").join("");
}

function slugify(s: string): string {
  return s.trim().toLowerCase().replace(/\s+/g, "-").replace(/[^a-z0-9-]/g, "");
}

function capitalizeFirst(s: string): string {
  return s.length === 0 ? s : s[0]!.toUpperCase() + s.slice(1);
}

function escapeHtml(s: string): string {
  return s
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}
