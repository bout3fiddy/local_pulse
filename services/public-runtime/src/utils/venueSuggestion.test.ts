import { describe, expect, it } from 'vitest';
import { extractCityFromVenueSuggestion } from './venueSuggestion';

describe('extractCityFromVenueSuggestion', () => {
  it('returns null for missing or empty subtitles', () => {
    expect(extractCityFromVenueSuggestion(null)).toBeNull();
    expect(extractCityFromVenueSuggestion(undefined)).toBeNull();
    expect(extractCityFromVenueSuggestion('')).toBeNull();
    expect(extractCityFromVenueSuggestion('   ')).toBeNull();
  });

  it('strips a Dutch postal prefix (digits + letters)', () => {
    expect(
      extractCityFromVenueSuggestion(
        'Stationsplein 15, 1017 PH Amsterdam, Netherlands',
      ),
    ).toBe('Amsterdam');
  });

  it('strips a numeric-only postal prefix', () => {
    expect(
      extractCityFromVenueSuggestion('10 Rue de Rivoli, 75001 Paris, France'),
    ).toBe('Paris');
  });

  it('returns the second-to-last segment verbatim when no postal prefix is present', () => {
    expect(
      extractCityFromVenueSuggestion('Some Street, Utrecht, Netherlands'),
    ).toBe('Utrecht');
  });

  it('returns null when the subtitle has too few segments to identify a city', () => {
    expect(extractCityFromVenueSuggestion('Just Netherlands')).toBeNull();
  });
});
