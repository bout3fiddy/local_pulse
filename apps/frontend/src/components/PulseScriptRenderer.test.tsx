import { render } from '@solidjs/testing-library';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import PulseScriptRenderer from './PulseScriptRenderer';

type MockObserverInstance = {
  callback: IntersectionObserverCallback;
  elements: Set<Element>;
};

const observerInstances: MockObserverInstance[] = [];
let originalIntersectionObserver: typeof IntersectionObserver | undefined;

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

describe('PulseScriptRenderer', () => {
  beforeEach(() => {
    originalIntersectionObserver = globalThis.IntersectionObserver;
    observerInstances.length = 0;
    globalThis.IntersectionObserver = MockIntersectionObserver;
  });

  afterEach(() => {
    if (originalIntersectionObserver) {
      globalThis.IntersectionObserver = originalIntersectionObserver;
      return;
    }
    delete (globalThis as Partial<typeof globalThis>).IntersectionObserver;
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
});
