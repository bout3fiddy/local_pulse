import { describe, expect, it } from 'vitest';
import { render } from './interpreter';

describe('pulse-script renderer', () => {
  it('omits ticketing rows from info table', () => {
    const markdown = `- **Tickets:** https://tickets.example.com`;
    const html = render(markdown);

    expect(html).not.toContain('expanded-info-link');
    expect(html).not.toContain('https://tickets.example.com');
  });

  it('omits ticketing variants from info table', () => {
    const markdown = `- **Ticketing URL:** https://tickets.example.com`;
    const html = render(markdown);

    expect(html).not.toContain('https://tickets.example.com');
  });

  it('renders tag lists with category classes', () => {
    const markdown = `- **Genre:** Jazz, Funk`;
    const html = render(markdown);

    expect(html).toContain('expanded-tag');
    expect(html).toContain('expanded-tag--genre');
    expect(html).toContain('JAZZ');
    expect(html).toContain('FUNK');
  });

  it('dedupes repeated spotify embeds in the same document', () => {
    const url = 'https://open.spotify.com/artist/abc123';
    const markdown = `${url}\n\n${url}`;
    const html = render(markdown);

    const occurrences = html.split('data-embed-provider="spotify"').length - 1;
    expect(occurrences).toBe(1);
  });

  it('dedupes spotify embed URLs against canonical URLs', () => {
    const url = 'https://open.spotify.com/artist/abc123';
    const embedUrl = 'https://open.spotify.com/embed/artist/abc123?utm_source=generator';
    const markdown = `${url}\n\n${embedUrl}`;
    const html = render(markdown);

    const occurrences = html.split('data-embed-provider="spotify"').length - 1;
    expect(occurrences).toBe(1);
  });
});
