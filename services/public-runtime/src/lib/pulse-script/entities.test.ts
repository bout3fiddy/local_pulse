import { describe, expect, it } from 'vitest';
import { processEntities, renderInlineVenueCard, renderTags } from './entities';

describe('pulse script entities', () => {
  it('renders entity references and CTA links', () => {
    const input = 'Meet [DJ Anna](@performer) · [Tickets](https://example.com/tix)';
    const output = processEntities(input);

    expect(output).toContain('data-entity-type="performer"');
    expect(output).toContain('href="#entity-dj-anna"');
    expect(output).toContain('expanded-btn--primary');
  });

  it('renders social and website icon links', () => {
    const instagram = processEntities('[Instagram](https://instagram.com/localpulse)');
    expect(instagram).toContain('expanded-social-icon-link');
    expect(instagram).toContain('instagram.svg');

    const website = processEntities('[Official Site](https://example.com)');
    expect(website).toContain('expanded-social-icon-link');
    expect(website).toContain('website.svg');
  });

  it('renders tag badges for comma-separated values', () => {
    const html = renderTags('house, techno', 'Genre');

    expect(html).toContain('expanded-tag--genre');
    expect(html).toContain('HOUSE');
    expect(html).toContain('TECHNO');
  });

  it('returns escaped text when no tag values', () => {
    expect(renderTags('   ', 'Genre')).toBe('   ');
  });

  it('renders inline venue cards with optional sub venue and address', () => {
    const withSubVenue = renderInlineVenueCard('Club', 'Basement, 123 Main St');
    expect(withSubVenue).toContain('CLUB');
    expect(withSubVenue).toContain('Basement');
    expect(withSubVenue).toContain('maps.google.com');

    const withoutAddress = renderInlineVenueCard('Venue', null);
    expect(withoutAddress).toContain('VENUE');
    expect(withoutAddress).not.toContain('maps.google.com');
  });

  it('prefers structured address components over inline heuristics', () => {
    const html = renderInlineVenueCard(
      'Melkweg',
      'Lijnbaansgracht, Amsterdam, Netherlands',
      {
        name: 'Melkweg',
        googlePlaces: {
          addressComponents: [
            { longText: 'Lijnbaansgracht', types: ['route'] },
            { longText: 'Amsterdam', types: ['locality'] },
            { longText: 'Netherlands', types: ['country'] },
          ],
        },
      }
    );

    expect(html).toContain('MELKWEG');
    expect(html).toContain('Lijnbaansgracht, Amsterdam, Netherlands');
    expect(html).not.toContain('· Lijnbaansgracht');
  });

  it('uses google places address without inferring sub-venue when components are missing', () => {
    const html = renderInlineVenueCard(
      'Melkweg',
      'Lijnbaansgracht, Amsterdam, Netherlands',
      {
        googlePlaces: {
          address: 'Lijnbaansgracht 234, 1017 PH Amsterdam, Netherlands',
          google_maps_uri: 'https://maps.google.com/?q=Melkweg',
        },
      }
    );

    expect(html).toContain('MELKWEG');
    expect(html).toContain('Lijnbaansgracht 234, 1017 PH Amsterdam, Netherlands');
    expect(html).not.toContain('· Lijnbaansgracht');
  });
});
