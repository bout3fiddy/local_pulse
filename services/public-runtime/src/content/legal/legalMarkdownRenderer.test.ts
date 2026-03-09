import { describe, expect, it } from 'vitest';
import { renderLegalMarkdown } from './legalMarkdownRenderer';

describe('renderLegalMarkdown', () => {
  it('wraps h2 sections in legal-section divs', () => {
    const md = '## Section One\n\nParagraph.\n\n## Section Two\n\nMore text.';
    const html = renderLegalMarkdown(md);

    expect(html).toContain('<section class="legal-section">');
    expect((html.match(/<section class="legal-section">/g) || []).length).toBe(2);
  });

  it('applies legal-heading class to h2 elements', () => {
    const html = renderLegalMarkdown('## My Heading\n\nText.');
    expect(html).toContain('<h2 class="legal-heading">My Heading</h2>');
  });

  it('applies legal-subheading class to h3 elements', () => {
    const html = renderLegalMarkdown('## Section\n\n### Subsection\n\nText.');
    expect(html).toContain('<h3 class="legal-subheading">Subsection</h3>');
  });

  it('applies legal-text class to paragraphs', () => {
    const html = renderLegalMarkdown('## Section\n\nHello world.');
    expect(html).toContain('<p class="legal-text">Hello world.</p>');
  });

  it('applies legal-list class to unordered lists', () => {
    const html = renderLegalMarkdown('## Section\n\n- Item one\n- Item two');
    expect(html).toContain('<ul class="legal-list">');
    expect(html).toContain('<li>Item one</li>');
    expect(html).toContain('<li>Item two</li>');
  });

  it('applies legal-link class to links', () => {
    const html = renderLegalMarkdown('## Section\n\n[click](https://example.com)');
    expect(html).toContain('class="legal-link"');
    expect(html).toContain('href="https://example.com"');
  });

  it('adds target blank for external links', () => {
    const html = renderLegalMarkdown('## Section\n\n[ext](https://example.com)');
    expect(html).toContain('target="_blank"');
    expect(html).toContain('rel="noopener noreferrer"');
  });

  it('does not add target blank for internal links', () => {
    const html = renderLegalMarkdown('## Section\n\n[int](/privacy)');
    expect(html).not.toContain('target="_blank"');
    expect(html).toContain('href="/privacy"');
    expect(html).toContain('class="legal-link"');
  });

  it('does not add target blank for mailto links', () => {
    const html = renderLegalMarkdown('## Section\n\n[email](mailto:test@example.com)');
    expect(html).not.toContain('target="_blank"');
    expect(html).toContain('href="mailto:test@example.com"');
  });

  it('preserves bold text within list items', () => {
    const html = renderLegalMarkdown('## Section\n\n- **Bold:** Normal text');
    expect(html).toContain('<strong>Bold:</strong>');
  });

  it('renders blockquotes with legal styling', () => {
    const html = renderLegalMarkdown('## Section\n\n> Quoted text');
    expect(html).toContain('class="legal-text"');
    expect(html).toContain('border-left');
  });
});
