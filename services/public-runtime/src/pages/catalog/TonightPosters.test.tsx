import { render, screen } from '@solidjs/testing-library';
import { Route, Router } from '@solidjs/router';
import { expect, it } from 'vitest';
import { buildEventSummary } from '@/test-utils/events';
import TonightPosters from './TonightPosters';

it("shows today's start time for an event that repeats at other times", async () => {
  const event = buildEventSummary({
    title: 'Minotaur',
    event_datetime: '2026-12-26T15:05:00.000Z',
    event_datetimes: ['2026-12-26T15:05:00.000Z', '2026-12-27T20:20:00.000Z'],
  });
  render(() => (
    <Router>
      <Route path="*" component={() => <TonightPosters events={[event]} dayKey="2026-12-27" />} />
    </Router>
  ));

  expect(await screen.findByText('21:20')).toBeInTheDocument();
  expect(screen.queryByText('16:05')).not.toBeInTheDocument();
});
