import { createRoot } from 'solid-js';
import type { EventDetail } from '@localpulse/api-contracts';
import { expect, it, vi } from 'vitest';

const fetchEvents = vi.hoisted(() => vi.fn(async (_query: object) => ({ events: [] })));
vi.mock('@/lib/api/events', () => ({ fetchEvents }));

import { useEventPageSimilar } from './useEventPageSimilar';

it('asks for the same URL on every view, so the edge can cache it', async () => {
  const detail = { poster: { poster_id: 'p1' }, event: { event_type: null } } as unknown as EventDetail;
  const view = () =>
    createRoot((dispose) => {
      useEventPageSimilar({
        detail: () => detail,
        venueCity: () => 'Utrecht',
        params: { citySlug: 'utrecht' } as never,
      });
      return dispose;
    });
  const first = view();
  await vi.waitFor(() => expect(fetchEvents).toHaveBeenCalledTimes(1));
  await new Promise((resolve) => setTimeout(resolve, 5));
  const second = view();
  await vi.waitFor(() => expect(fetchEvents).toHaveBeenCalledTimes(2));
  first();
  second();
  expect(fetchEvents.mock.calls[0]).toEqual(fetchEvents.mock.calls[1]);
  expect(fetchEvents.mock.calls[0]![0]).toMatchObject({ time_intent: 'upcoming' });
});
