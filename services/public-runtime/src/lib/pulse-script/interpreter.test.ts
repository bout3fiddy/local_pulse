import { describe, it, expect } from 'vitest';
import { render, renderDocument, PulseInterpreter } from './interpreter';

describe('PulseInterpreter', () => {
  describe('render', () => {
    it('returns placeholder for empty markdown', () => {
      const result = render('');
      expect(result).toContain('No content');
    });

    it('renders H1 headings', () => {
      const result = render('# Main Title');
      expect(result).toContain('<h2');
      expect(result).toContain('Main Title');
    });

    it('renders H2 as section headers with brackets', () => {
      const result = render('## Section');
      expect(result).toContain('[ SECTION ]');
    });

    it('renders paragraphs', () => {
      const result = render('This is a paragraph.');
      expect(result).toContain('This is a paragraph.');
    });

    it('processes entity references with data attributes', () => {
      const result = render('Check out [Artist Name](@musician)');
      expect(result).toContain('data-entity-type="musician"');
      expect(result).toContain('data-entity-name="Artist Name"');
      expect(result).toContain('Artist Name');
    });

    it('renders Spotify embeds as deferred placeholders', () => {
      const result = render('https://open.spotify.com/artist/0k17h0D3J5VfsdmQ1iZtE9');
      expect(result).toContain('expanded-spotify-embed');
      expect(result).toContain('data-embed-url');
      expect(result).toContain('spotify-embed-placeholder');
      expect(result).not.toContain('<iframe');
    });

    it('renders SoundCloud embeds as deferred placeholders', () => {
      const result = render('https://soundcloud.com/artist-name/track-name');
      expect(result).toContain('expanded-soundcloud-embed');
      expect(result).toContain('data-embed-url');
      expect(result).toContain('soundcloud-embed-placeholder');
      expect(result).not.toContain('<iframe');
    });

    it('renders YouTube embeds as iframes', () => {
      const result = render('https://www.youtube.com/watch?v=dQw4w9WgXcQ');
      expect(result).toContain('iframe');
      expect(result).toContain('youtube.com/embed');
    });

    it('renders key-value lists with labels', () => {
      const result = render('- **Time:** 20:00\n- **Price:** €15');
      expect(result).toContain('TIME');
      expect(result).toContain('PRICE');
      expect(result).toContain('20:00');
      expect(result).toContain('€15');
    });

    it('formats JSON price values', () => {
      const result = render('- **Price:** {"amount": 12, "currency": "EUR"}');
      expect(result).toContain('€12');
      expect(result).not.toContain('{"amount"');
    });

    it('renders price details when JSON lacks numbers', () => {
      const result = render('- **Price:** {"details": "Check ticketing"}');
      expect(result).toContain('Check ticketing');
      expect(result).not.toContain('{"details"');
    });

    it('highlights numeric values in info fields', () => {
      const result = render('- **Time:** 20:00');
      expect(result).toContain('20:00');
      expect(result).toContain('expanded-number-highlight');
    });

    it('renders tags as uppercase badges', () => {
      const result = render('- **Genre:** Electronic, Techno');
      expect(result).toContain('ELECTRONIC');
      expect(result).toContain('TECHNO');
    });

    it('renders external links', () => {
      const result = render('[Get Tickets](https://example.com)\n');
      expect(result).toContain('Get Tickets');
      expect(result).toContain('https://example.com');
    });

    it('renders blockquotes', () => {
      const result = render('> A quote');
      expect(result).toContain('<blockquote');
      expect(result).toContain('A quote');
    });
  });

  describe('renderDocument', () => {
    it('parses main content and entities', () => {
      const markdown = `# Event Title

Some description.

## Entity: Artist One

# Artist One

Dutch DJ.

- **Type:** Musician
- **Genre:** Electronic
`;
      const result = renderDocument(markdown);

      expect(result).toContain('Event Title');
      expect(result).toContain('Some description');
      expect(result).toContain('ARTIST ONE');
      expect(result).toContain('Dutch DJ');
    });

    it('skips venue entities', () => {
      const markdown = `# Event

## Entity: Venue Name

# Venue Name

- **Type:** Venue
- **Address:** Street 123
`;
      const result = renderDocument(markdown);

      expect(result).not.toContain('id="entity-venue-name"');
    });

    it('handles documents without entities', () => {
      const markdown = '# Just a Title\n\nSome content.';
      const result = renderDocument(markdown);

      expect(result).toContain('Just a Title');
      expect(result).toContain('Some content');
    });

    it('decodes HTML entities in entity titles before escaping', () => {
      const markdown = `# Event

## Entity: M&gt;O&gt;S

# M&gt;O&gt;S

Entity details.`;

      const result = renderDocument(markdown);

      expect(result).toContain('M&gt;O&gt;S');
      expect(result).not.toContain('M&amp;GT;O&amp;GT;S');
    });
  });

  describe('parseDocument', () => {
    it('splits main content from entities', () => {
      const markdown = `Main content

## Entity: First

First entity content

## Entity: Second

Second entity content`;

      const { main, entities } = PulseInterpreter.parseDocument(markdown);

      expect(main).toBe('Main content');
      expect(entities).toHaveLength(2);
      expect(entities[0].name).toBe('First');
      expect(entities[1].name).toBe('Second');
    });

    it('handles document with no entities', () => {
      const markdown = 'Just main content here';

      const { main, entities } = PulseInterpreter.parseDocument(markdown);

      expect(main).toBe('Just main content here');
      expect(entities).toHaveLength(0);
    });

    it('handles single entity', () => {
      const markdown = `Main

## Entity: Only One

Content`;

      const { main, entities } = PulseInterpreter.parseDocument(markdown);

      expect(main).toBe('Main');
      expect(entities).toHaveLength(1);
      expect(entities[0].name).toBe('Only One');
    });
  });

  describe('compact mode', () => {
    it('renders only the first Spotify embed in compact mode', () => {
      const markdown = `# Event

https://open.spotify.com/artist/first123

Some text.

https://open.spotify.com/artist/second456`;

      const result = render(markdown, { compact: true });

      // Should contain first embed
      expect(result).toContain('first123');
      // Should NOT contain second embed
      expect(result).not.toContain('second456');
    });

    it('renders compact embed with smaller height in compact mode', () => {
      const markdown = 'https://open.spotify.com/artist/abc123';

      const result = render(markdown, { compact: true });

      expect(result).toContain('expanded-spotify-embed--compact');
      expect(result).toContain('expanded-spotify-embed--deferred');
    });

    it('renders full embed height in normal mode', () => {
      const markdown = 'https://open.spotify.com/artist/abc123';

      const result = render(markdown, { compact: false });

      expect(result).toContain('expanded-spotify-embed--deferred');
      expect(result).not.toContain('expanded-spotify-embed--compact');
    });

    it('renders all Spotify embeds in normal mode', () => {
      const markdown = `# Event

https://open.spotify.com/artist/first123

Some text.

https://open.spotify.com/artist/second456`;

      const result = render(markdown, { compact: false });

      // Both embeds should be present
      expect(result).toContain('first123');
      expect(result).toContain('second456');
    });

    it('skips Spotify link embeds after first in compact mode', () => {
      const markdown = `# Event

[Spotify](https://open.spotify.com/artist/first123)

Some text.

[Spotify](https://open.spotify.com/artist/second456)`;

      const result = render(markdown, { compact: true });

      // Should contain first embed
      expect(result).toContain('first123');
      // Should NOT contain second embed
      expect(result).not.toContain('second456');
    });

    it('skips entity cards in compact mode', () => {
      const markdown = `# Event Title

Main content.

## Entity: Artist Name

# Artist Name

Artist bio.`;

      const result = renderDocument(markdown, { compact: true });

      expect(result).toContain('Event Title');
      expect(result).toContain('Main content');
      // Entity card should be skipped
      expect(result).not.toContain('entity-artist-name');
      expect(result).not.toContain('Artist bio');
    });

    it('includes entity cards in normal mode', () => {
      const markdown = `# Event Title

Main content.

## Entity: Artist Name

# Artist Name

- **Type:** Musician

Artist bio.`;

      const result = renderDocument(markdown, { compact: false });

      expect(result).toContain('Event Title');
      expect(result).toContain('entity-artist-name');
      expect(result).toContain('ARTIST NAME');
    });

    it('still renders YouTube embeds in compact mode', () => {
      const markdown = 'https://www.youtube.com/watch?v=dQw4w9WgXcQ';

      const result = render(markdown, { compact: true });

      expect(result).toContain('iframe');
      expect(result).toContain('youtube.com/embed');
    });

    it('handles mixed Spotify URL and link in compact mode', () => {
      const markdown = `# Event

https://open.spotify.com/artist/bareUrl123

[Spotify](https://open.spotify.com/artist/linkUrl456)`;

      const result = render(markdown, { compact: true });

      // Only bare URL (first) should be rendered
      expect(result).toContain('bareUrl123');
      expect(result).not.toContain('linkUrl456');
    });
  });
});
