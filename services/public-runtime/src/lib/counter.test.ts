import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { count, countVisit, resolveSource } from './counter';

describe('resolveSource', () => {
  it.each([
    ['?via=Tivoli QR', 'https://www.google.com/', 'tivoli-qr'],
    ['?utm_source=instagram', '', 'instagram'],
    ['', 'https://www.google.com/search?q=secret', 'google.com'],
    ['', 'https://www.localpulse.nl/', 'direct'],
    ['', '', 'direct'],
    ['?via=---', '', 'direct'],
  ])('%s from %s is %s', (search, referrer, expected) => {
    expect(resolveSource(search, referrer, 'localpulse.nl')).toBe(expected);
  });
});

describe('counting', () => {
  const beacon = vi.fn((_url: string, _body: Blob) => true);
  // jsdom's Blob has no text().
  const readJson = (blob: Blob) =>
    new Promise((resolve) => {
      const reader = new FileReader();
      reader.onload = () => resolve(JSON.parse(String(reader.result)));
      reader.readAsText(blob);
    });
  const sent = () => Promise.all(beacon.mock.calls.map(([, blob]) => readJson(blob)));

  beforeEach(() => {
    beacon.mockClear();
    localStorage.clear();
    Object.defineProperty(navigator, 'sendBeacon', { value: beacon, configurable: true });
  });
  afterEach(() => history.replaceState({}, '', '/'));

  it('keeps the source of the visit for later actions', async () => {
    history.replaceState({}, '', '/events/utrecht/e/show--1?via=cafe-1');
    countVisit();
    history.replaceState({}, '', '/cities/utrecht');
    count('ticket_click', 'utrecht');
    expect(await sent()).toEqual([
      { action: 'visit', city: 'utrecht', source: 'cafe-1' },
      { action: 'ticket_click', city: 'utrecht', source: 'cafe-1' },
    ]);
  });

  it('sends nothing for a crawler', () => {
    const agent = vi
      .spyOn(navigator, 'userAgent', 'get')
      .mockReturnValue('Mozilla/5.0 Chrome/159.0.0.0 (compatible; meta-webindexer/1.1 (+https://x/crawler))');
    countVisit();
    agent.mockRestore();
    expect(beacon).not.toHaveBeenCalled();
  });

  it('?count=off stops counting until ?count=on', () => {
    history.replaceState({}, '', '/?count=off');
    countVisit();
    count('ticket_click', 'utrecht');
    expect(beacon).not.toHaveBeenCalled();
    history.replaceState({}, '', '/?count=on');
    countVisit();
    expect(beacon).toHaveBeenCalledTimes(1);
  });
});
