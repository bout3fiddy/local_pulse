import { describe, expect, it } from 'vitest';
import {
  normalizeRichTextParagraph,
  renderInlineMarkdown,
  stripMarkdownForPlainText,
} from './richText';

describe('richText', () => {
  it('preserves entity refs for safe escaping while stripping ordinary markdown links and code ticks', () => {
    const input =
      '**Bold** with *emphasis*, [DJ Hyperdrive](@artist), [tickets](https://example.com), and `code`';

    expect(normalizeRichTextParagraph(input)).toBe(
      '**Bold** with *emphasis*, [DJ Hyperdrive](@artist), tickets, and code',
    );
  });

  it('renders entity refs as plain text with no dead links or button roles', () => {
    const html = renderInlineMarkdown(
      normalizeRichTextParagraph(
        '**Bold** with *emphasis* and [DJ Hyperdrive](@artist)',
      ),
    );

    expect(html).toBe('Bold with emphasis and DJ Hyperdrive');
    expect(html).not.toContain('<a');
    expect(html).not.toContain('href="#"');
    expect(html).not.toContain('role="button"');
  });

  it('does not let emphasis parsing mutate entity names containing asterisks', () => {
    const html = renderInlineMarkdown(
      normalizeRichTextParagraph('[B*Witched](@artist) and *real emphasis*'),
    );

    expect(html).toBe('B*Witched and real emphasis');
    expect(html).not.toContain('<a');
    expect(html).not.toContain('<em>');
  });

  it('strips markdown for plain-text entity descriptions', () => {
    expect(
      stripMarkdownForPlainText(
        '**Bold** text with *emphasis*, [venue](https://example.com), and `code`',
      ),
    ).toBe('Bold text with emphasis, venue, and code');
  });
});
