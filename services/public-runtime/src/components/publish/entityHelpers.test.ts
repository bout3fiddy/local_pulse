import { describe, expect, it } from 'vitest';
import type { EventEntityDraft } from '@localpulse/api-contracts';
import {
  SOCIAL_LINK_ORDER,
  entityLinkLabel,
  getEntityLinks,
  getEntityTypeLabel,
  humanizeEntityRole,
} from './entityHelpers';

function entityWithLinks(
  links: Array<{ type: string; url: string }> | null,
): EventEntityDraft {
  return {
    name: 'DJ Test',
    entity_type: 'artist',
    description: null,
    event_role: null,
    links,
  };
}

describe('getEntityLinks', () => {
  it('returns an empty array when links is null or empty', () => {
    expect(getEntityLinks(entityWithLinks(null))).toEqual([]);
    expect(getEntityLinks(entityWithLinks([]))).toEqual([]);
  });

  it('preserves URL, type, and known-platform label for a single instagram link', () => {
    const result = getEntityLinks(
      entityWithLinks([
        { type: 'instagram', url: 'https://instagram.com/dj_test' },
      ]),
    );
    expect(result).toHaveLength(1);
    expect(result[0]).toMatchObject({
      type: 'instagram',
      url: 'https://instagram.com/dj_test',
      label: 'Instagram',
      known: true,
    });
  });

  it('orders known link types by SOCIAL_LINK_ORDER regardless of input order', () => {
    const input = [
      { type: 'facebook', url: 'https://fb.com/x' },
      { type: 'instagram', url: 'https://ig.com/x' },
      { type: 'spotify', url: 'https://spotify.com/x' },
    ];
    const result = getEntityLinks(entityWithLinks(input));
    const types = result.map((r) => r.type);
    expect(types).toEqual(['instagram', 'spotify', 'facebook']);
    expect(SOCIAL_LINK_ORDER.indexOf('instagram')).toBeLessThan(
      SOCIAL_LINK_ORDER.indexOf('spotify'),
    );
  });

  it('appends unknown types after known types and humanizes their label', () => {
    const result = getEntityLinks(
      entityWithLinks([
        { type: 'press_kit', url: 'https://example.com/press.pdf' },
        { type: 'instagram', url: 'https://instagram.com/dj_test' },
      ]),
    );
    expect(result.map((r) => r.type)).toEqual(['instagram', 'press_kit']);
    expect(result[1]).toMatchObject({ known: false, label: 'Press Kit' });
  });

  it('filters out blocked schemes and blank types', () => {
    const result = getEntityLinks(
      entityWithLinks([
        { type: 'instagram', url: 'javascript:alert(1)' },
        { type: '', url: 'https://example.com' },
        { type: '   ', url: 'https://example.com' },
        { type: 'website', url: 'https://example.com' },
      ]),
    );
    expect(result).toHaveLength(1);
    expect(result[0].type).toBe('website');
  });
});

describe('humanizeEntityRole & getEntityTypeLabel', () => {
  it('formats snake_case roles in sentence case', () => {
    expect(humanizeEntityRole('live_act')).toBe('Live act');
    expect(humanizeEntityRole('HEADLINER')).toBe('Headliner');
    expect(humanizeEntityRole('Guest DJ')).toBe('Guest DJ');
    expect(
      getEntityTypeLabel({
        name: 'A',
        entity_type: 'artist',
        event_role: 'opening_act',
        description: null,
        links: null,
      }),
    ).toBe('Opening act');
  });
});

describe('entityLinkLabel', () => {
  it('returns platform label for known types and humanizes unknown ones', () => {
    expect(entityLinkLabel('instagram')).toBe('Instagram');
    expect(entityLinkLabel('spotify')).toBe('Spotify');
    expect(entityLinkLabel('press_kit')).toBe('Press Kit');
    expect(entityLinkLabel('')).toBe('Link');
  });
});
