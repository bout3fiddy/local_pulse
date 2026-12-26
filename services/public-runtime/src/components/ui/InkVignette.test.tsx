import { render } from '@solidjs/testing-library';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { VIGNETTES, type VignetteName } from '@/lib/ink/vignettes';
import { INK_PALETTES } from '@/lib/ink/palette';
import { setTheme } from '@/lib/theme';
import InkVignette from './InkVignette';

const names = Object.keys(VIGNETTES) as VignetteName[];

describe('InkVignette', () => {
  const inks = new Set<string>();
  const frames = new Map<number, FrameRequestCallback>();
  let visibility: (entries: { isIntersecting: boolean }[]) => void = () => {};
  let reduced = false;
  let clears = 0;

  /** A 2D context that takes every call, refuses NaN, and forbids lettering. */
  const context = (canvas: HTMLCanvasElement) =>
    new Proxy({ canvas } as Record<string, unknown>, {
      get(target, key: string) {
        if (key in target) return target[key];
        if (key === 'createImageData') return (w: number, h: number) => ({ data: new Uint8ClampedArray(w * h * 4) });
        return (...args: unknown[]) => {
          if (key === 'fillText' || key === 'strokeText') throw new Error('no text in the art');
          if (args.some((arg) => typeof arg === 'number' && !Number.isFinite(arg))) throw new Error(`${key}(${args})`);
          if (key === 'clearRect') clears++;
          return {};
        };
      },
      set(target, key: string, value) {
        if (key === 'fillStyle' && typeof value === 'string') inks.add(value);
        target[key] = value;
        return true;
      },
    });

  const step = (time: number) => {
    const queued = [...frames.values()];
    frames.clear();
    queued.forEach((frame) => frame(time));
  };

  beforeEach(() => {
    inks.clear();
    frames.clear();
    reduced = false;
    clears = 0;
    setTheme('dark');
    let id = 0;
    vi.stubGlobal('requestAnimationFrame', (frame: FrameRequestCallback) => (frames.set(++id, frame), id));
    vi.stubGlobal('cancelAnimationFrame', (handle: number) => frames.delete(handle));
    vi.stubGlobal('matchMedia', () => ({ matches: reduced }));
    vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} });
    vi.stubGlobal('IntersectionObserver', class {
      constructor(callback: typeof visibility) { visibility = callback; }
      observe() {}
      disconnect() {}
    });
    vi.spyOn(HTMLCanvasElement.prototype, 'clientWidth', 'get').mockReturnValue(200);
    vi.spyOn(HTMLCanvasElement.prototype, 'clientHeight', 'get').mockReturnValue(160);
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockImplementation(function (this: HTMLCanvasElement) {
      return context(this) as unknown as null;
    });
  });

  afterEach(() => {
    setTheme('dark');
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it.each(names)('draws "%s" as decoration, without lettering, through a minute of motion', (name) => {
    const { container } = render(() => <InkVignette name={name} />);
    expect(container.querySelector('canvas')).toHaveAttribute('aria-hidden', 'true');
    visibility([{ isIntersecting: true }]);
    const now = vi.spyOn(performance, 'now');
    for (let time = 500; time <= 60_000; time += 500) {
      now.mockReturnValue(time);
      step(time);
    }
    expect(clears).toBeGreaterThan(100);
  });

  it('stops off screen and never starts under reduced motion', () => {
    const { unmount } = render(() => <InkVignette name="raincoat" />);
    visibility([{ isIntersecting: true }]);
    expect(frames.size).toBe(1);
    visibility([{ isIntersecting: false }]);
    expect(frames.size).toBe(0);
    unmount();

    reduced = true;
    clears = 0;
    render(() => <InkVignette name="raincoat" />);
    visibility([{ isIntersecting: true }]);
    expect(frames.size).toBe(0);
    expect(clears).toBe(1);
  });

  it('repaints in the other palette when the theme changes', () => {
    reduced = true;
    render(() => <InkVignette name="raincoat" />);
    expect(inks).toContain(INK_PALETTES.dark.storm);
    inks.clear();
    setTheme('light');
    expect(inks).toContain(INK_PALETTES.light.storm);
  });
});
