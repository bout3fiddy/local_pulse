import { describe, expect, it } from 'vitest';
import { extractPulseScriptSummary } from './pulseScript';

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
      '=== ENTITY:',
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
});
