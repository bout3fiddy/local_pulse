import { describe, it, expect } from 'vitest';
import {
  isRawSocialMetadata,
  extractEntityDescriptionFromScript,
  resolveEntityDescription,
} from './eventPageEntityDescription';
import type { Entity } from '@/types/event';

function makeEntity(overrides: Partial<Entity> = {}): Entity {
  return {
    entity_id: '1',
    name: 'Lesse',
    entity_type: 'performer',
    confidence: null,
    is_musical: false,
    description: null,
    event_role: null,
    social_media: null,
    google_places: null,
    spotify: null,
    soundcloud: null,
    google_kg: null,
    enriched_at: null,
    ...overrides,
  };
}

describe('isRawSocialMetadata', () => {
  it('detects social platform prefixes', () => {
    expect(isRawSocialMetadata('instagram: @foo')).toBe(true);
    expect(isRawSocialMetadata('Spotify: some profile')).toBe(true);
    expect(isRawSocialMetadata('Managed by Agency X')).toBe(true);
  });

  it('detects dense @handles', () => {
    expect(isRawSocialMetadata('@djfoo @barlive bookings')).toBe(true);
  });

  it('does not flag normal prose', () => {
    expect(isRawSocialMetadata('Lesse is an experimental electronic artist from the Netherlands.')).toBe(false);
  });
});

describe('extractEntityDescriptionFromScript', () => {
  const script = [
    '# Event Title',
    'Some header paragraph about the event.',
    '',
    '## Entity: Lesse',
    '- **Role:** Performer',
    'Lesse is an experimental electronic artist exploring the intersection of ambient and club music.',
    'https://soundcloud.com/lesse',
    '',
    '## Entity: Venue X',
    'Venue X is a cultural space in Utrecht.',
  ].join('\n');

  it('extracts prose from matching entity section', () => {
    const desc = extractEntityDescriptionFromScript(script, 'Lesse');
    expect(desc).toBe('Lesse is an experimental electronic artist exploring the intersection of ambient and club music.');
  });

  it('returns null for missing entity', () => {
    expect(extractEntityDescriptionFromScript(script, 'Unknown Artist')).toBeNull();
  });

  it('returns null for null/undefined script', () => {
    expect(extractEntityDescriptionFromScript(null, 'Lesse')).toBeNull();
    expect(extractEntityDescriptionFromScript(undefined, 'Lesse')).toBeNull();
  });

  it('extracts from last entity section (no next heading)', () => {
    const desc = extractEntityDescriptionFromScript(script, 'Venue X');
    expect(desc).toBe('Venue X is a cultural space in Utrecht.');
  });
});

describe('resolveEntityDescription', () => {
  const script = [
    '## Entity: Lesse',
    'Lesse creates immersive sonic environments that blur genre boundaries.',
  ].join('\n');

  it('prefers event-scoped pulse script description over polluted DB description', () => {
    const entity = makeEntity({
      name: 'Lesse',
      description: 'The Lesse is a river in Belgium, a tributary of the Meuse.',
    });
    const result = resolveEntityDescription(entity, script);
    expect(result).toBe('Lesse creates immersive sonic environments that blur genre boundaries.');
  });

  it('falls back to entity.description when no script match', () => {
    const entity = makeEntity({
      name: 'Other Artist',
      description: 'A talented musician from Amsterdam.',
    });
    const result = resolveEntityDescription(entity, script);
    expect(result).toBe('A talented musician from Amsterdam.');
  });

  it('skips raw social metadata descriptions', () => {
    const entity = makeEntity({
      name: 'Other Artist',
      description: 'instagram: @otherartist @mgmt bookings',
    });
    const result = resolveEntityDescription(entity, null);
    expect(result).toBeNull();
  });

  it('falls back to SoundCloud description', () => {
    const entity = makeEntity({
      name: 'SCArtist',
      soundcloud: { description: 'Electronic producer from Rotterdam.' } as Entity['soundcloud'],
    });
    const result = resolveEntityDescription(entity, null);
    expect(result).toBe('Electronic producer from Rotterdam.');
  });

  it('falls back to Spotify genres', () => {
    const entity = makeEntity({
      name: 'SpotifyArtist',
      spotify: { genres: ['ambient', 'electronica', 'drone'] } as Entity['spotify'],
    });
    const result = resolveEntityDescription(entity, null);
    expect(result).toBe('ambient, electronica, drone');
  });

  it('returns null when no description source is available', () => {
    const entity = makeEntity({ name: 'NoInfo' });
    expect(resolveEntityDescription(entity, null)).toBeNull();
  });

  it('collapsed and expanded views get the same description (the core bug)', () => {
    const entity = makeEntity({
      name: 'Lesse',
      description: 'The Lesse is a river in Belgium, a tributary of the Meuse.',
    });
    // Both should resolve identically through the same function
    const collapsed = resolveEntityDescription(entity, script);
    const expanded = resolveEntityDescription(entity, script);
    expect(collapsed).toBe(expanded);
    expect(collapsed).toBe('Lesse creates immersive sonic environments that blur genre boundaries.');
  });
});
