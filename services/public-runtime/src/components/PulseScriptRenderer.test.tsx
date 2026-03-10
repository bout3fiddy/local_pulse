import { render } from '@solidjs/testing-library';
import { createSignal } from 'solid-js';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import PulseScriptRenderer from './PulseScriptRenderer';

type MockObserverInstance = {
  callback: IntersectionObserverCallback;
  elements: Set<Element>;
};

const observerInstances: MockObserverInstance[] = [];
let originalIntersectionObserver: typeof IntersectionObserver | undefined;
let originalMatchMedia: typeof window.matchMedia | undefined;

class MockIntersectionObserver implements IntersectionObserver {
  readonly root: Element | null = null;
  readonly rootMargin: string = '';
  readonly thresholds: ReadonlyArray<number> = [];
  private callback: IntersectionObserverCallback;
  private elements = new Set<Element>();

  constructor(callback: IntersectionObserverCallback) {
    this.callback = callback;
    observerInstances.push({ callback, elements: this.elements });
  }

  observe(target: Element) {
    this.elements.add(target);
  }

  unobserve(target: Element) {
    this.elements.delete(target);
  }

  disconnect() {
    this.elements.clear();
  }

  takeRecords(): IntersectionObserverEntry[] {
    return [];
  }
}

const triggerIntersection = (element: Element, isIntersecting: boolean) => {
  observerInstances.forEach((observer) => {
    if (!observer.elements.has(element)) return;
    observer.callback(
      [{ isIntersecting, target: element } as IntersectionObserverEntry],
      {} as IntersectionObserver
    );
  });
};

const renderWithMarkdown = (markdown: string) => {
  const { container } = render(() => (
    <PulseScriptRenderer markdown={markdown} />
  ));
  return container;
};

const renderWithCompactMarkdown = (markdown: string) => {
  const { container } = render(() => (
    <PulseScriptRenderer markdown={markdown} compact={true} />
  ));
  return container;
};

const setMobileViewport = (enabled: boolean) => {
  window.matchMedia = ((query: string) => ({
    matches: enabled,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  })) as typeof window.matchMedia;
};

describe('PulseScriptRenderer', () => {
  beforeEach(() => {
    originalIntersectionObserver = globalThis.IntersectionObserver;
    observerInstances.length = 0;
    globalThis.IntersectionObserver = MockIntersectionObserver;

    originalMatchMedia = window.matchMedia;
  });

  afterEach(() => {
    if (originalIntersectionObserver) {
      globalThis.IntersectionObserver = originalIntersectionObserver;
    } else {
      delete (globalThis as Partial<typeof globalThis>).IntersectionObserver;
    }

    if (originalMatchMedia) {
      window.matchMedia = originalMatchMedia;
    } else {
      delete (window as Partial<typeof window>).matchMedia;
    }
  });

  it('strips unapproved iframes', () => {
    const container = renderWithMarkdown(
      '<iframe src="https://evil.example.com/embed"></iframe>'
    );

    const iframe = container.querySelector('iframe');
    expect(iframe).toBeNull();
  });

  it('strips inline style attributes', () => {
    const container = renderWithMarkdown(
      '<p style="color:red">Hello</p>'
    );

    const paragraph = container.querySelector('p');
    expect(paragraph).toBeTruthy();
    expect(paragraph?.getAttribute('style')).toBeNull();
  });

  it('allows Spotify embeds', () => {
    const container = renderWithMarkdown(
      '<iframe src="https://open.spotify.com/embed/track/123"></iframe>'
    );

    const iframe = container.querySelector('iframe');
    expect(iframe).toBeTruthy();
    expect(iframe?.getAttribute('src')).toContain('open.spotify.com/embed');
  });

  it('allows SoundCloud embeds', () => {
    const container = renderWithMarkdown(
      '<iframe src="https://w.soundcloud.com/player/?url=https%3A%2F%2Fsoundcloud.com%2Fartist%2Ftrack"></iframe>'
    );

    const iframe = container.querySelector('iframe');
    expect(iframe).toBeTruthy();
    expect(iframe?.getAttribute('src')).toContain('w.soundcloud.com/player');
  });

  it('skips deferred embed observers when markup has no embeds', () => {
    renderWithMarkdown('Plain text only.');

    expect(observerInstances).toHaveLength(0);
  });

  it('lazy-loads SoundCloud embeds when visible', () => {
    const container = renderWithMarkdown(
      'https://soundcloud.com/artist/track'
    );

    expect(container.querySelector('iframe')).toBeNull();

    const wrapper = container.querySelector('.expanded-soundcloud-embed');
    expect(wrapper).toBeTruthy();
    triggerIntersection(wrapper! as Element, true);

    const iframe = container.querySelector('iframe');
    expect(iframe).toBeTruthy();
  });

  it('lazy-loads Spotify embeds when visible', () => {
    const container = renderWithMarkdown(
      'https://open.spotify.com/artist/abc123'
    );

    expect(container.querySelector('iframe')).toBeNull();

    const wrapper = container.querySelector('.expanded-spotify-embed');
    expect(wrapper).toBeTruthy();
    triggerIntersection(wrapper! as Element, true);

    const iframe = container.querySelector('iframe');
    expect(iframe).toBeTruthy();
  });

  it('keeps Spotify embeds mounted after leaving the viewport', () => {
    const container = renderWithMarkdown(
      'https://open.spotify.com/artist/abc123'
    );

    const wrapper = container.querySelector('.expanded-spotify-embed');
    expect(wrapper).toBeTruthy();
    triggerIntersection(wrapper! as Element, true);
    expect(container.querySelector('iframe')).toBeTruthy();

    triggerIntersection(wrapper! as Element, false);
    expect(container.querySelector('iframe')).toBeTruthy();
  });

  it('activates Spotify embeds before iframe is appended', () => {
    const container = renderWithMarkdown(
      'https://open.spotify.com/artist/abc123'
    );

    const wrapper = container.querySelector('.expanded-spotify-embed') as HTMLElement | null;
    expect(wrapper).toBeTruthy();
    if (!wrapper) {
      throw new Error('Expected Spotify embed wrapper to be rendered');
    }

    const originalAppend = wrapper.appendChild.bind(wrapper);
    let activeAtAppend = false;
    wrapper.appendChild = ((node: Node) => {
      activeAtAppend = wrapper.classList.contains('expanded-spotify-embed--active');
      return originalAppend(node);
    }) as typeof wrapper.appendChild;

    triggerIntersection(wrapper as Element, true);

    expect(activeAtAppend).toBe(true);
  });

  it('skips rewriting unchanged markup on compact toggle rerender', async () => {
    setMobileViewport(false);

    let toggleCompact = () => {};
    const markdown = 'First paragraph.';
    const { container } = render(() => {
      const [compact, setCompact] = createSignal(false);
      toggleCompact = () => setCompact((value) => !value);
      return <PulseScriptRenderer markdown={markdown} compact={compact()} />;
    });

    const renderer = container.querySelector('.pulse-script-rendered');
    expect(renderer).toBeTruthy();
    if (!renderer) {
      throw new Error('Expected pulse script renderer root element');
    }

    await Promise.resolve();
    const paragraphBeforeToggle = renderer.querySelector('.expanded-event-description');
    expect(paragraphBeforeToggle).toBeTruthy();

    toggleCompact();
    await Promise.resolve();
    await Promise.resolve();

    const paragraphAfterToggle = renderer.querySelector('.expanded-event-description');
    expect(paragraphAfterToggle).toBe(paragraphBeforeToggle);
  });

  it('truncates to two paragraphs in compact mode on mobile', async () => {
    setMobileViewport(true);
    const container = renderWithCompactMarkdown(
      'First paragraph.\n\nSecond paragraph.\n\nThird paragraph.'
    );

    await Promise.resolve();
    await Promise.resolve();

    const paragraphs = container.querySelectorAll('.expanded-event-description');
    expect(paragraphs).toHaveLength(2);
    expect(container.textContent).toContain('First paragraph.');
    expect(container.textContent).toContain('Second paragraph.');
    expect(container.textContent).not.toContain('Third paragraph.');
  });

  it('keeps the first paragraph and Spotify embed in compact mode on mobile', async () => {
    setMobileViewport(true);
    const container = renderWithCompactMarkdown(
      'First paragraph.\n\nSecond paragraph.\n\n[spotify](https://open.spotify.com/track/abc123)'
    );

    await Promise.resolve();
    await Promise.resolve();

    const paragraphs = container.querySelectorAll('.expanded-event-description');
    expect(paragraphs).toHaveLength(1);
    expect(paragraphs[0].textContent).toContain('First paragraph.');
    expect(container.textContent).not.toContain('Second paragraph.');

    const embed = container.querySelector('.expanded-spotify-embed');
    expect(embed).toBeTruthy();
  });
});
