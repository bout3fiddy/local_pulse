import { createRoot, createMemo, createSignal } from 'solid-js';
import { describe, expect, it } from 'vitest';
import type { ResolvedEventContent } from './EventExpansion.hooks';
import type { PosterMedia } from '@/types/event';

/**
 * Tests for the ResolvedEventContent data clump interface.
 *
 * Verifies that the interface correctly groups the resolved event display
 * fields and that concrete accessor values satisfy the contract.
 */

describe('ResolvedEventContent interface', () => {
  it('accepts accessor fields with expected types', () => {
    createRoot((dispose) => {
      const content: ResolvedEventContent = {
        displayLocation: () => 'AMSTERDAM',
        resolvedTitle: () => 'Test Event',
        resolvedPosterUrl: () => '/posters/test.jpg',
        resolvedPosterMedia: () => [],
        resolvedEventDatetime: () => '2026-03-07T20:00:00',
        resolvedEventDatetimes: () => ['2026-03-07T20:00:00', '2026-03-08T20:00:00'],
        resolvedVenueMapsUrl: () => 'https://maps.google.com/place/test',
        resolvedVenueOverride: () => ({
          name: 'Test Venue',
          googlePlaces: { place_id: 'abc', name: 'Test Venue' },
        }),
        resolvedPulseScript: () => '# Test Event\n**Type:** Concert',
        splitPulseScript: () => ({ header: '# Test Event', body: '**Type:** Concert' }),
        resolvedTicketingUrl: () => 'https://tickets.example.com',
        eventType: () => 'Concert',
      };

      expect(content.displayLocation()).toBe('AMSTERDAM');
      expect(content.resolvedTitle()).toBe('Test Event');
      expect(content.resolvedPosterUrl()).toBe('/posters/test.jpg');
      expect(content.resolvedPosterMedia()).toEqual([]);
      expect(content.resolvedEventDatetime()).toBe('2026-03-07T20:00:00');
      expect(content.resolvedEventDatetimes()).toHaveLength(2);
      expect(content.resolvedVenueMapsUrl()).toContain('maps.google.com');
      expect(content.resolvedVenueOverride()?.name).toBe('Test Venue');
      expect(content.resolvedPulseScript()).toContain('# Test Event');
      expect(content.splitPulseScript().header).toBe('# Test Event');
      expect(content.resolvedTicketingUrl()).toContain('tickets');
      expect(content.eventType()).toBe('Concert');

      dispose();
    });
  });

  it('accepts null and undefined values for optional fields', () => {
    createRoot((dispose) => {
      const content: ResolvedEventContent = {
        displayLocation: () => null,
        resolvedTitle: () => 'Untitled',
        resolvedPosterUrl: () => '/fallback.jpg',
        resolvedPosterMedia: () => [],
        resolvedEventDatetime: () => null,
        resolvedEventDatetimes: () => null,
        resolvedVenueMapsUrl: () => null,
        resolvedVenueOverride: () => undefined,
        resolvedPulseScript: () => null,
        splitPulseScript: () => ({ header: '', body: '' }),
        resolvedTicketingUrl: () => undefined,
        eventType: () => null,
      };

      expect(content.displayLocation()).toBeNull();
      expect(content.resolvedEventDatetime()).toBeNull();
      expect(content.resolvedEventDatetimes()).toBeNull();
      expect(content.resolvedVenueMapsUrl()).toBeNull();
      expect(content.resolvedVenueOverride()).toBeUndefined();
      expect(content.resolvedPulseScript()).toBeNull();
      expect(content.resolvedTicketingUrl()).toBeUndefined();
      expect(content.eventType()).toBeNull();

      dispose();
    });
  });

  it('works with SolidJS createMemo accessors', () => {
    createRoot((dispose) => {
      const [title, setTitle] = createSignal('Initial Title');
      const [media] = createSignal<PosterMedia[]>([]);

      const content: ResolvedEventContent = {
        displayLocation: createMemo(() => 'BERLIN'),
        resolvedTitle: createMemo(() => title()),
        resolvedPosterUrl: createMemo(() => '/poster.jpg'),
        resolvedPosterMedia: createMemo(() => media()),
        resolvedEventDatetime: createMemo(() => null),
        resolvedEventDatetimes: createMemo(() => null),
        resolvedVenueMapsUrl: createMemo(() => null),
        resolvedVenueOverride: createMemo(() => undefined),
        resolvedPulseScript: createMemo(() => null),
        splitPulseScript: createMemo(() => ({ header: '', body: '' })),
        resolvedTicketingUrl: createMemo(() => null),
        eventType: createMemo(() => null),
      };

      expect(content.resolvedTitle()).toBe('Initial Title');

      setTitle('Updated Title');
      expect(content.resolvedTitle()).toBe('Updated Title');

      dispose();
    });
  });
});
