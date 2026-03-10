import { describe, expect, it } from 'vitest';
import { buildFeaturedSummary, extractPulseScriptSummary } from './pulseScript';

describe('extractPulseScriptSummary', () => {
  it('removes entity sections and event details from the script', () => {
    const script = [
      '# Sample Event',
      '',
      'This is the intro paragraph.',
      '',
      '## Event Details',
      '- **Date:** 2026-01-15',
      '',
      '## Entity: Some Artist',
      '- **Entity:** Some Artist',
    ].join('\n');

    const result = extractPulseScriptSummary(script);

    expect(result).toBe('This is the intro paragraph.');
  });

  it('supports lowercase event details heading and strips the title', () => {
    const script = [
      '# Another Event',
      '',
      'Line one.',
      'Line two.',
      '',
      '## Event details',
      '- **Venue:** The Spot',
    ].join('\n');

    const result = extractPulseScriptSummary(script);

    expect(result).toBe('Line one.\nLine two.');
  });

  it('falls back to the event description when the summary is empty', () => {
    const script = [
      '# Only Title',
      '',
      '## Event Details',
      '- **Date:** 2026-01-15',
    ].join('\n');

    const result = buildFeaturedSummary(script, 'Short description.');

    expect(result).toBe('Short description.');
  });

  it('skips whitespace-only descriptions before using metadata fallbacks', () => {
    const script = [
      '# Only Title',
      '',
      '## Event Details',
      '- **Date:** 2026-01-15',
    ].join('\n');

    const result = buildFeaturedSummary(script, '   ', 'Immersive techno night', 'Electric');

    expect(result).toBe('Immersive techno night');
  });

  it('trims fallback metadata before returning it', () => {
    const result = buildFeaturedSummary('', null, '  Late-night jazz session  ', '  Cozy  ');

    expect(result).toBe('Late-night jazz session');
  });
});
