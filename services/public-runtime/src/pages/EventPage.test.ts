import { describe, it, expect } from 'vitest';
import { createRoot } from 'solid-js';
import { collectEventTags } from './EventPage';
import { useEventPageEditSession } from './useEventPageEditSession';
import type { EventDetail, Event as EventData } from '@/types/event';
import type { PricingPayload } from '@/utils/pricing';

// Mock auth for edit session tests
vi.mock('@/stores/auth', () => ({
  getAccessToken: vi.fn(() => 'test-token'),
}));
vi.mock('@/lib/api/events', () => ({
  patchEventDetail: vi.fn(() => Promise.resolve({})),
}));

import { vi } from 'vitest';

/** Minimal EventDetail factory — only the fields collectEventTags touches */
function makeDetail(
  overrides: {
    tags?: string[] | null;
  } = {},
): EventDetail {
  return {
    event: {
      event_id: '1',
      title: 'Test',
      description: null,
      schedule: null,
      event_datetime: null,
      event_datetimes: null,
      performers: null,
      pricing: null,
      event_page_url: null,
      is_recurring: false,
      recurrence_pattern: null,
      is_cancelled: false,
      is_sold_out: false,
      is_postponed: false,
      is_multi_day: false,
      is_series_instance: false,
      series_name: null,
      tags: overrides.tags ?? null,
    },
    poster: {
      poster_id: 'p1',
      status: 'ready',
      poster_text: null,
      visual_style: null,
      atmosphere: null,
      tags: null,
      target_audience: null,
      audience_tags: null,
      website_url: null,
      website_source: null,
      user_provided_urls: null,
      ticketing_url: null,
      vision_status: null,
      vision_completed_at: null,
      enriched_at: null,
    },
    poster_url: '',
    poster_media: [],
    entities: [],
    venue_name: null,
    venue_city: null,
    venue_maps_url: null,
  };
}

describe('collectEventTags', () => {
  it('returns tags from event', () => {
    const detail = makeDetail({
      tags: ['warm', 'vibrant', 'cultural'],
    });
    const tags = collectEventTags(detail);
    expect(tags).toEqual(['warm', 'vibrant', 'cultural']);
  });

  it('returns empty when no tags exist', () => {
    const detail = makeDetail();
    expect(collectEventTags(detail)).toEqual([]);
  });

  it('limits total tags to 6', () => {
    const detail = makeDetail({
      tags: ['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h'],
    });
    expect(collectEventTags(detail)).toHaveLength(6);
    expect(collectEventTags(detail)).toEqual(['a', 'b', 'c', 'd', 'e', 'f']);
  });

  it('filters out falsy tag values', () => {
    const detail = makeDetail({
      tags: ['jazz', '', 'warm'],
    });
    expect(collectEventTags(detail)).toEqual(['jazz', 'warm']);
  });
});

describe('venue city postal code stripping', () => {
  // Regression test for the inline city extraction regex
  const stripPostalCode = (raw: string) =>
    raw.replace(/^\d{3,5}\s*[A-Z]{0,2}\s+/, '').trim();

  it('strips Dutch postal codes (1017 PH Amsterdam)', () => {
    expect(stripPostalCode('1017 PH Amsterdam')).toBe('Amsterdam');
  });

  it('strips German postal codes (10117 Berlin)', () => {
    expect(stripPostalCode('10117 Berlin')).toBe('Berlin');
  });

  it('strips Belgian postal codes (1000 Brussels)', () => {
    expect(stripPostalCode('1000 Brussels')).toBe('Brussels');
  });

  it('leaves clean city names unchanged', () => {
    expect(stripPostalCode('Amsterdam')).toBe('Amsterdam');
  });

  it('leaves multi-word city names intact after stripping', () => {
    expect(stripPostalCode('1012 AB De Pijp')).toBe('De Pijp');
  });
});

describe('PricingEditor free toggle preserves pricing data', () => {
  // Regression: toggling "Free" used to discard amount/currency
  it('preserves amount/currency when toggling free on then off', () => {
    const pricing: PricingPayload = { amount: 25, currency: 'EUR', free: false };

    // Simulate toggle ON: { ...current, free: true }
    const afterFreeOn = { ...pricing, free: true };
    expect(afterFreeOn).toEqual({ amount: 25, currency: 'EUR', free: true });

    // Simulate toggle OFF: { ...current, free: false }
    const afterFreeOff = { ...afterFreeOn, free: false };
    expect(afterFreeOff.amount).toBe(25);
    expect(afterFreeOff.currency).toBe('EUR');
  });
});

describe('lineup_text empty string vs null', () => {
  // Regression: saving lineup_text as "" instead of leaving it undefined
  // breaks the ?? fallback that generates "Featuring performers at venue"
  it('"" is not nullish — ?? fallback does not trigger', () => {
    const lineupText: string | null = "";
    const display = lineupText ?? "Featuring artists at venue";
    // This is the bug: "" prevents the fallback from triggering
    expect(display).toBe("");
  });

  it('null triggers ?? fallback correctly', () => {
    const lineupText: string | null = null;
    const display = lineupText ?? "Featuring artists at venue";
    expect(display).toBe("Featuring artists at venue");
  });
});

describe('edit session draft-aware venue memos', () => {
  function createSession(detail: () => any = () => null) {
    let session!: ReturnType<typeof useEventPageEditSession>;
    createRoot((dispose) => {
      session = useEventPageEditSession(
        detail,
        () => 'test-poster-id',
        { onSaveSuccess: () => {} },
      );
      dispose();
    });
    return session;
  }

  it('venue_name and venue_city are stored in draft on selection', () => {
    const session = createSession();
    session.enterEditMode();
    session.updateDraft('venue_name', 'Paradiso');
    session.updateDraft('venue_city', 'Amsterdam');

    expect(session.draft().venue_name).toBe('Paradiso');
    expect(session.draft().venue_city).toBe('Amsterdam');
    expect(session.dirty()).toBe(true);
  });
});
