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
    expect(html).toContain('href="#"');
    expect(html).toContain('role="button"');
    expect(html).toContain('tabindex="0"');
  });

  it('does not let emphasis parsing mutate entity-ref markup', () => {
    const html = renderInlineMarkdown(
      normalizeRichTextParagraph('[B*Witched](@artist) and *real emphasis*')
    );

    expect(html).toContain('data-entity-name="B*Witched"');
    expect(html).toContain('>B*Witched</a>');
    expect(html).toContain('event-page-inline-em');
    expect(html).toContain('real emphasis</span>');
  });

  it('cycles through distinct colors for successive bold tags', () => {
    const html = renderInlineMarkdown('**One** **Two** **Three**');
    const colors = [...html.matchAll(/style="color:([^"]+)"/g)].map((match) => match[1]);

    expect(colors.slice(0, 3)).toEqual(['#3A5A6B', '#B2491F', '#7A4F9A']);
  });

  it('strips markdown for plain-text entity descriptions', () => {
    expect(
      stripMarkdownForPlainText('**Bold** text with *emphasis*, [venue](https://example.com), and `code`')
    ).toBe('Bold text with emphasis, venue, and code');
  });
});
