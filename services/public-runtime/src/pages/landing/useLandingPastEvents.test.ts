import { createRoot, createSignal } from 'solid-js';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { EventsResponse } from '@localpulse/api-contracts';
import { useLandingPastEvents } from './useLandingPastEvents';

const fetchPastEventsMock = vi.fn();

vi.mock('@/lib/api', () => ({
  fetchPastEvents: (args: { city?: string }) => fetchPastEventsMock(args),
}));

function buildResponse(titles: string[]): EventsResponse {
  return {
    events: titles.map((title, i) => ({
      poster_id: `${title}-${i + 1}`,
      title,
      schedule: null,
      event_datetime: null,
      event_datetimes: null,
      venue_name: null,
      venue_city: null,
      venue_maps_url: null,
      performers: null,
      pricing: null,
      tags: null,
      event_type: null,
      poster_url: `/api/posters/${i + 1}.jpg`,
      poster_media: [],
      is_recurring: false,
      recurrence_pattern: null,
      is_multi_day: false,
      is_series_instance: false,
      series_name: null,
      embed_urls: [],
      ticketing_url: null,
      is_rejected: false,
      rejection_reason: null,
      rejection_details: null,
    })),
    count: titles.length,
    has_more: false,
    next_cursor: null,
  };
}

const flushEffects = async () => {
  await Promise.resolve();
  await Promise.resolve();
};

describe('useLandingPastEvents', () => {
  beforeEach(() => {
    fetchPastEventsMock.mockReset();
  });

  it('does not fetch while disabled — Past tab pays nothing on idle sessions', async () => {
    fetchPastEventsMock.mockResolvedValue(buildResponse(['Old']));

    await new Promise<void>((resolve) => {
      createRoot(async (dispose) => {
        const [enabled] = createSignal(false);
        const [citySlug] = createSignal<string | null>(null);

        const past = useLandingPastEvents({ enabled, citySlug });

        await flushEffects();
        expect(fetchPastEventsMock).not.toHaveBeenCalled();
        expect(past.events()).toEqual([]);

        dispose();
        resolve();
      });
    });
  });

  it('fetches once enabled flips true and exposes the rows', async () => {
    fetchPastEventsMock.mockResolvedValue(buildResponse(['Past A', 'Past B']));

    await new Promise<void>((resolve) => {
      createRoot(async (dispose) => {
        const [enabled, setEnabled] = createSignal(false);
        const [citySlug] = createSignal<string | null>(null);

        const past = useLandingPastEvents({ enabled, citySlug });

        setEnabled(true);
        await vi.waitFor(() => {
          expect(fetchPastEventsMock).toHaveBeenCalled();
        });
        await flushEffects();
        expect(past.events().map((e) => e.title)).toEqual(['Past A', 'Past B']);

        dispose();
        resolve();
      });
    });
  });

  it('refetches when city slug changes — Past respects the chip scope', async () => {
    fetchPastEventsMock
      .mockResolvedValueOnce(buildResponse(['Anywhere']))
      .mockResolvedValueOnce(buildResponse(['Just Amsterdam']));

    await new Promise<void>((resolve) => {
      createRoot(async (dispose) => {
        const [enabled] = createSignal(true);
        const [citySlug, setCitySlug] = createSignal<string | null>(null);

        const past = useLandingPastEvents({ enabled, citySlug });

        await vi.waitFor(() => {
          expect(past.events().map((e) => e.title)).toEqual(['Anywhere']);
        });
        expect(fetchPastEventsMock).toHaveBeenCalledWith({});

        setCitySlug('amsterdam');
        await vi.waitFor(() => {
          expect(past.events().map((e) => e.title)).toEqual(['Just Amsterdam']);
        });
        expect(fetchPastEventsMock).toHaveBeenLastCalledWith({
          city: 'amsterdam',
        });

        dispose();
        resolve();
      });
    });
  });
});
