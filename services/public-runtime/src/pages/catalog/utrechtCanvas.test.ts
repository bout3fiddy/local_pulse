import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { INK_PALETTES } from '@/lib/ink/palette';
import { mountUtrechtCanvas, type UtrechtCanvas } from './utrechtCanvas';

/** A 2D context that accepts every call and remembers the fills it was given. */
function fakeContext(canvas: HTMLCanvasElement, fills: Set<string>) {
  const store: Record<string, unknown> = { canvas };
  return new Proxy(store, {
    get(target, key: string) {
      if (key in target) return target[key];
      if (key === 'createImageData') return (w: number, h: number) => ({ data: new Uint8ClampedArray(w * h * 4) });
      return (...args: unknown[]) => {
        for (const arg of args) if (typeof arg === 'number' && !Number.isFinite(arg)) throw new Error(`${key}(${args})`);
        return {};
      };
    },
    set(target, key: string, value) {
      if (key === 'fillStyle' && typeof value === 'string') fills.add(value);
      target[key] = value;
      return true;
    },
  });
}

describe('mountUtrechtCanvas', () => {
  const fills = new Set<string>();
  const frames = new Map<number, FrameRequestCallback>();
  const observers: { callback: (entries: { isIntersecting: boolean }[]) => void; disconnect: () => void }[] = [];
  let now = 0;
  let reduced = false;
  let runwayTop = 0;
  let drawing: UtrechtCanvas | null = null;
  const onTitlePassed = vi.fn();

  /** Run queued animation frames `count` times, `step` ms apart. */
  const advance = (count: number, step = 40) => {
    for (let i = 0; i < count; i++) {
      now += step;
      const queued = [...frames.values()];
      frames.clear();
      queued.forEach((frame) => frame(now));
    }
  };

  function mount(width = 1440, height = 900) {
    const sized = <K extends 'div' | 'canvas'>(tag: K, h: number) => {
      const el = document.createElement(tag);
      Object.defineProperty(el, 'clientWidth', { value: width });
      Object.defineProperty(el, 'clientHeight', { value: h });
      return el;
    };
    const runway = document.createElement('div');
    runway.getBoundingClientRect = () => new DOMRect(0, runwayTop, width, height * 1.85);
    drawing = mountUtrechtCanvas({
      runway,
      viewport: sized('div', height),
      sheet: document.createElement('div'),
      canvas: sized('canvas', height * 1.42),
      theme: 'dark',
      onTitlePassed,
    });
    return drawing;
  }

  beforeEach(() => {
    fills.clear();
    frames.clear();
    observers.length = 0;
    now = 0;
    reduced = false;
    runwayTop = 0;
    onTitlePassed.mockReset();
    let id = 0;
    vi.stubGlobal('requestAnimationFrame', (frame: FrameRequestCallback) => (frames.set(++id, frame), id));
    vi.stubGlobal('cancelAnimationFrame', (handle: number) => frames.delete(handle));
    vi.stubGlobal('DOMRect', class {
      constructor(public x: number, public top: number, public width: number, public height: number) {}
      get bottom() { return this.top + this.height; }
    });
    class Observer {
      disconnect = vi.fn();
      observe = vi.fn();
      constructor(public callback: (entries: { isIntersecting: boolean }[]) => void) {
        observers.push(this);
      }
    }
    vi.stubGlobal('ResizeObserver', Observer);
    vi.stubGlobal('IntersectionObserver', Observer);
    vi.stubGlobal('matchMedia', () => ({ matches: reduced }));
    vi.spyOn(performance, 'now').mockImplementation(() => now);
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockImplementation(function (this: HTMLCanvasElement) {
      return fakeContext(this, fills) as unknown as null;
    });
  });

  afterEach(() => {
    drawing?.dispose();
    drawing = null;
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it.each([
    ['wide', 1440, 900],
    ['upright', 390, 844],
  ])('plays the whole %s loop with finite coordinates', (_name, width, height) => {
    expect(mount(width, height)).not.toBeNull();
    // 60 seconds in half-second steps covers every gag, including the raincloud chase.
    expect(() => advance(120, 500)).not.toThrow();
    expect(fills).toContain(INK_PALETTES.dark.storm);
  });

  it('redraws in the new palette when the theme changes', () => {
    mount();
    expect(fills).not.toContain(INK_PALETTES.light.paper);
    fills.clear();
    drawing?.setTheme('light');
    expect(fills).toContain(INK_PALETTES.light.paper);
    expect(fills).not.toContain(INK_PALETTES.dark.paper);
  });

  it('reports the title leaving and coming back', () => {
    mount();
    expect(onTitlePassed).toHaveBeenLastCalledWith(false);
    runwayTop = -1500;
    advance(3);
    expect(onTitlePassed).toHaveBeenLastCalledWith(true);
    runwayTop = 0;
    advance(3);
    expect(onTitlePassed).toHaveBeenLastCalledWith(false);
    expect(onTitlePassed).toHaveBeenCalledTimes(3);
  });

  it('stops the loop off screen and resumes on return', () => {
    mount();
    const visibility = observers[observers.length - 1];
    visibility.callback([{ isIntersecting: false }]);
    advance(2);
    expect(frames.size).toBe(0);
    visibility.callback([{ isIntersecting: true }]);
    expect(frames.size).toBe(1);
  });

  it('draws once and never animates under reduced motion', () => {
    reduced = true;
    mount();
    expect(fills.size).toBeGreaterThan(0);
    expect(frames.size).toBe(0);
  });

  it('cancels frames, observers and listeners on dispose', () => {
    reduced = true;
    const remove = vi.spyOn(window, 'removeEventListener');
    mount();
    drawing?.dispose();
    expect(remove).toHaveBeenCalledWith('scroll', expect.any(Function));
    reduced = false;
    mount();
    expect(frames.size).toBe(1);
    drawing?.dispose();
    expect(frames.size).toBe(0);
    observers.forEach((observer) => expect(observer.disconnect).toHaveBeenCalled());
  });

  it('declines politely where there is no canvas', () => {
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);
    expect(mount()).toBeNull();
  });
});
