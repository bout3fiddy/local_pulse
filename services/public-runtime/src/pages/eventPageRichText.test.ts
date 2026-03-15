import { describe, expect, it } from 'vitest';
import { normalizeRichTextParagraph, renderInlineMarkdown, stripMarkdownForPlainText } from './eventPageRichText';

describe('eventPageRichText', () => {
  it('preserves emphasis and entity refs for rich text rendering', () => {
    const input = '**Bold** with *emphasis*, [DJ Hyperdrive](@artist), [tickets](https://example.com), and `code`';

    expect(normalizeRichTextParagraph(input)).toBe(
      '**Bold** with *emphasis*, [DJ Hyperdrive](@artist), tickets, and code'
    );
  });

  it('renders preserved inline markdown into styled HTML', () => {
    const html = renderInlineMarkdown(
      normalizeRichTextParagraph('**Bold** with *emphasis* and [DJ Hyperdrive](@artist)')
    );

    expect(html).toContain('event-page-inline-tag');
    expect(html).toContain('event-page-inline-em');
    expect(html).toContain('data-entity-name="DJ Hyperdrive"');
  });

  it('strips markdown for plain-text entity descriptions', () => {
    expect(
      stripMarkdownForPlainText('**Bold** text with *emphasis*, [venue](https://example.com), and `code`')
    ).toBe('Bold text with emphasis, venue, and code');
  });
});
