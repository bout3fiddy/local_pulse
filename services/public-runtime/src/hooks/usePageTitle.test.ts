import { createRoot, createSignal } from 'solid-js';
import { afterEach, describe, expect, it } from 'vitest';
import { formatPageTitle, usePageTitle } from './usePageTitle';

describe('formatPageTitle', () => {
  it('returns site name only when segment is null', () => {
    expect(formatPageTitle(null)).toBe('Local Pulse');
  });

  it('returns site name only when segment is undefined', () => {
    expect(formatPageTitle(undefined)).toBe('Local Pulse');
  });

  it('returns site name only when segment is empty string', () => {
    expect(formatPageTitle('')).toBe('Local Pulse');
  });

  it('formats segment with site name', () => {
    expect(formatPageTitle('About')).toBe('About | Local Pulse');
  });

  it('matches server-side SEO format (seo_routes.py)', () => {
    expect(formatPageTitle('Jazz Night at Tivoli')).toBe(
      'Jazz Night at Tivoli | Local Pulse',
    );
  });
});

describe('usePageTitle', () => {
  const originalTitle = document.title;

  afterEach(() => {
    document.title = originalTitle;
  });

  it('sets document.title for a static segment', async () => {
    document.title = 'Initial';

    await new Promise<void>((resolve) => {
      createRoot((dispose) => {
        usePageTitle(() => 'About');
        queueMicrotask(() => {
          expect(document.title).toBe('About | Local Pulse');
          dispose();
          resolve();
        });
      });
    });
  });

  it('sets document.title to site name when segment is null', async () => {
    document.title = 'Initial';

    await new Promise<void>((resolve) => {
      createRoot((dispose) => {
        usePageTitle(() => null);
        queueMicrotask(() => {
          expect(document.title).toBe('Local Pulse');
          dispose();
          resolve();
        });
      });
    });
  });

  it('updates reactively when segment changes', async () => {
    document.title = 'Initial';

    await new Promise<void>((resolve) => {
      createRoot((dispose) => {
        const [segment, setSegment] = createSignal<string | null>(null);
        usePageTitle(segment);

        queueMicrotask(() => {
          expect(document.title).toBe('Local Pulse');
          setSegment('Jazz Night');

          queueMicrotask(() => {
            expect(document.title).toBe('Jazz Night | Local Pulse');
            dispose();
            resolve();
          });
        });
      });
    });
  });

  it('restores previous title on cleanup', async () => {
    document.title = 'Previous Title';

    await new Promise<void>((resolve) => {
      createRoot((dispose) => {
        usePageTitle(() => 'About');

        queueMicrotask(() => {
          expect(document.title).toBe('About | Local Pulse');
          dispose();

          queueMicrotask(() => {
            expect(document.title).toBe('Previous Title');
            resolve();
          });
        });
      });
    });
  });

  // Regression: MAK-372 — title must update when async event data resolves
  it('updates title when async data resolves (regression MAK-372)', async () => {
    document.title = 'Local Pulse';

    await new Promise<void>((resolve) => {
      createRoot((dispose) => {
        const [eventTitle, setEventTitle] = createSignal<
          string | undefined
        >(undefined);
        usePageTitle(eventTitle);

        queueMicrotask(() => {
          expect(document.title).toBe('Local Pulse');

          setEventTitle('Underground Jazz @ Tivoli');

          queueMicrotask(() => {
            expect(document.title).toBe(
              'Underground Jazz @ Tivoli | Local Pulse',
            );
            dispose();
            resolve();
          });
        });
      });
    });
  });
});
