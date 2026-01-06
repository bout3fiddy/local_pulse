import { describe, expect, it, beforeEach } from 'vitest';
import { addPreconnect } from './resourceHints';

describe('addPreconnect', () => {
  beforeEach(() => {
    document.head.innerHTML = '';
  });

  it('adds a preconnect link for a valid url', () => {
    addPreconnect('https://example.com/path');

    const link = document.querySelector('link[rel="preconnect"]');
    expect(link).toBeInTheDocument();
    expect(link?.getAttribute('href')).toBe('https://example.com');
  });

  it('does not add a link for invalid urls', () => {
    addPreconnect('not a url');

    expect(document.querySelector('link[rel="preconnect"]')).toBeNull();
  });

  it('does not duplicate existing preconnect links', () => {
    addPreconnect('https://example.com/path');
    addPreconnect('https://example.com/other');

    const links = document.querySelectorAll('link[rel="preconnect"]');
    expect(links).toHaveLength(1);
  });
});
