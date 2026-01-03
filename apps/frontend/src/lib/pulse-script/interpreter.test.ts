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

    it('renders Spotify embeds as iframes', () => {
      const result = render('https://open.spotify.com/artist/0k17h0D3J5VfsdmQ1iZtE9');
      expect(result).toContain('iframe');
      expect(result).toContain('spotify.com/embed');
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

=== ENTITY: Artist One ===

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

=== ENTITY: Venue Name ===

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
  });

  describe('parseDocument', () => {
    it('splits main content from entities', () => {
      const markdown = `Main content

=== ENTITY: First ===

First entity content

=== ENTITY: Second ===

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

=== ENTITY: Only One ===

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

      expect(result).toContain('height="80"');
      expect(result).toContain('expanded-spotify-embed--compact');
    });

    it('renders full embed height in normal mode', () => {
      const markdown = 'https://open.spotify.com/artist/abc123';

      const result = render(markdown, { compact: false });

      expect(result).toContain('height="352"');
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

=== ENTITY: Artist Name ===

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

=== ENTITY: Artist Name ===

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

  describe('Spotify embed deduplication', () => {
    // Helper to count Spotify embeds (matches opening iframe tags only)
    const countSpotifyEmbeds = (html: string): number => {
      return (html.match(/<iframe[^>]*spotify/g) || []).length;
    };

    it('deduplicates same Spotify ID appearing twice in main content', () => {
      const markdown = `# Event

https://open.spotify.com/artist/0ikiOZC4SDG6OrgHLESydg

Some text in between.

https://open.spotify.com/artist/0ikiOZC4SDG6OrgHLESydg`;

      const result = render(markdown);

      // Count Spotify embeds - should be exactly 1
      expect(countSpotifyEmbeds(result)).toBe(1);
      expect(result).toContain('0ikiOZC4SDG6OrgHLESydg');
    });

    it('deduplicates same Spotify ID across bare URL and link syntax', () => {
      const markdown = `# Event

https://open.spotify.com/artist/abc123

[Spotify](https://open.spotify.com/artist/abc123)`;

      const result = render(markdown);

      // Count Spotify embeds - should be exactly 1
      expect(countSpotifyEmbeds(result)).toBe(1);
    });

    it('allows different Spotify IDs to both render', () => {
      const markdown = `# Event

https://open.spotify.com/artist/firstArtist123

https://open.spotify.com/artist/secondArtist456`;

      const result = render(markdown);

      // Both different artists should render
      expect(result).toContain('firstArtist123');
      expect(result).toContain('secondArtist456');
      expect(countSpotifyEmbeds(result)).toBe(2);
    });

    it('deduplicates Spotify embed across main content and entity card', () => {
      const markdown = `# Peter Doherty at TivoliVredenburg

English musician [Peter Doherty](@artist) brings his tour.

https://open.spotify.com/artist/0ikiOZC4SDG6OrgHLESydg

=== ENTITY: Peter Doherty ===

# Peter Doherty

- **Type:** Artist
- **Genre:** indie rock

https://open.spotify.com/artist/0ikiOZC4SDG6OrgHLESydg

Peter Doherty is an English musician.`;

      const result = renderDocument(markdown);

      // Should contain only ONE Spotify embed (the one in main content)
      expect(countSpotifyEmbeds(result)).toBe(1);

      // The embed should still be present
      expect(result).toContain('0ikiOZC4SDG6OrgHLESydg');
    });

    it('deduplicates [Spotify](url) link in entity when bare URL in main', () => {
      const markdown = `# Event

https://open.spotify.com/artist/mainArtist123

=== ENTITY: Main Artist ===

# Main Artist

[Spotify](https://open.spotify.com/artist/mainArtist123)

Bio text.`;

      const result = renderDocument(markdown);

      // Should contain only ONE embed
      expect(countSpotifyEmbeds(result)).toBe(1);
    });

    it('allows supporting artist embed when main artist embed is in description', () => {
      const markdown = `# Concert

Main artist performs.

https://open.spotify.com/artist/mainArtist123

=== ENTITY: Main Artist ===

# Main Artist

https://open.spotify.com/artist/mainArtist123

=== ENTITY: Support Act ===

# Support Act

https://open.spotify.com/artist/supportAct456`;

      const result = renderDocument(markdown);

      // Main artist: 1 embed (in description, not in entity)
      // Support act: 1 embed (in entity)
      // Total: 2 embeds
      expect(countSpotifyEmbeds(result)).toBe(2);

      expect(result).toContain('mainArtist123');
      expect(result).toContain('supportAct456');
    });

    it('handles the Peter Doherty bug case: both link and bare URL in entity', () => {
      const markdown = `# Peter Doherty at TivoliVredenburg

[Peter Doherty](@artist) brings his 2026 European Tour.

https://open.spotify.com/artist/0ikiOZC4SDG6OrgHLESydg

=== ENTITY: Peter Doherty ===

# Peter Doherty

- **Type:** Artist

[Spotify](https://open.spotify.com/artist/0ikiOZC4SDG6OrgHLESydg)

https://open.spotify.com/artist/0ikiOZC4SDG6OrgHLESydg

Peter Doherty is an English musician.`;

      const result = renderDocument(markdown);

      // Should contain only ONE embed despite 3 occurrences of the same URL
      expect(countSpotifyEmbeds(result)).toBe(1);
    });

    it('deduplicates across different Spotify content types with same ID', () => {
      // Same ID but different type (artist vs track) should both render
      // Different IDs with same type should both render
      const markdown = `# Event

https://open.spotify.com/artist/sameId123

https://open.spotify.com/track/sameId123`;

      const result = render(markdown);

      // Both should render since type:id combinations are different
      expect(countSpotifyEmbeds(result)).toBe(2);
    });
  });
});
