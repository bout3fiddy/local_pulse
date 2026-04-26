import { describe, expect, it } from 'vitest';
import { parseParagraphs, renderParagraphsInto } from './text';

describe('parseParagraphs', () => {
  it('splits prose on blank lines', () => {
    expect(parseParagraphs('one\n\ntwo')).toEqual(['one', 'two']);
  });

  it('trims and drops empties', () => {
    expect(parseParagraphs('  one \n\n\n  two  \n\n')).toEqual(['one', 'two']);
  });
});

describe('renderParagraphsInto', () => {
  it('replaces children with one <p> per paragraph', () => {
    const host = document.createElement('div');
    renderParagraphsInto(host, ['first paragraph', 'second paragraph']);
    expect(host.children.length).toBe(2);
    expect(host.children[0].tagName).toBe('P');
    expect(host.children[1].tagName).toBe('P');
    expect(host.children[0].textContent).toBe('first paragraph');
    expect(host.children[1].textContent).toBe('second paragraph');
  });

  it('treats paragraph text as plain text (no HTML injection)', () => {
    const host = document.createElement('div');
    renderParagraphsInto(host, ['<script>alert(1)</script>']);
    expect(host.children.length).toBe(1);
    expect(host.children[0].tagName).toBe('P');
    expect(host.querySelector('script')).toBeNull();
    expect(host.children[0].textContent).toBe('<script>alert(1)</script>');
  });

  it('renders nothing when paragraphs is empty', () => {
    const host = document.createElement('div');
    host.appendChild(document.createElement('span'));
    renderParagraphsInto(host, []);
    expect(host.children.length).toBe(0);
  });
});
