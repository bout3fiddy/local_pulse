import { fireEvent, render } from '@solidjs/testing-library';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { INK_PALETTES } from '@/lib/ink/palette';
import FooterCanalEdge from './FooterCanalEdge';

const WIDTH = 1000;
const HEIGHT = 132;
/** The cat sits above the mooring post at the right-hand edge. */
const CAT = { clientX: 938, clientY: 48 };

describe('FooterCanalEdge', () => {
  let frame: FrameRequestCallback | undefined;
  let now = 0;
  let reduced = false;
  let coralDots = 0;

  const step = (count: number) => {
    for (let i = 0; i < count; i++) {
      now += 70;
      coralDots = 0;
      frame?.(now);
    }
  };

  beforeEach(() => {
    frame = undefined;
    now = 20_000;
    reduced = false;
    vi.spyOn(performance, 'now').mockImplementation(() => now);
    vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => ((frame = callback), 1));
    vi.stubGlobal('cancelAnimationFrame', () => {});
    vi.stubGlobal('matchMedia', () => ({ matches: reduced }));
    vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} });
    vi.stubGlobal('IntersectionObserver', class {
      constructor(private callback: (entries: { isIntersecting: boolean }[]) => void) {}
      observe() { this.callback([{ isIntersecting: true }]); }
      disconnect() {}
    });
    vi.spyOn(HTMLCanvasElement.prototype, 'clientWidth', 'get').mockReturnValue(WIDTH);
    vi.spyOn(HTMLCanvasElement.prototype, 'clientHeight', 'get').mockReturnValue(HEIGHT);
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockImplementation(function (this: HTMLCanvasElement) {
      let fill = '';
      return new Proxy({ canvas: this } as Record<string, unknown>, {
        get: (target, key: string) => {
          if (key in target) return target[key];
          if (key === 'createImageData') return (w: number, h: number) => ({ data: new Uint8ClampedArray(w * h * 4) });
          return () => {
            if (key === 'arc' && fill === INK_PALETTES.dark.coral) coralDots++;
            return {};
          };
        },
        set: (target, key: string, value) => {
          if (key === 'fillStyle') fill = String(value);
          target[key] = value;
          return true;
        },
      }) as unknown as null;
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('makes the cat blush while a mouse is on it, and stops afterwards', () => {
    render(() => <FooterCanalEdge />);
    step(3);
    const calm = coralDots; // its nose

    fireEvent(document, new MouseEvent('pointermove', CAT));
    step(20);
    expect(coralDots).toBe(calm + 2);

    fireEvent(document, new MouseEvent('pointermove', { clientX: 10, clientY: 400 }));
    step(60);
    expect(coralDots).toBe(calm);
  });

  it('notices a tap that is over before the next drawing', () => {
    render(() => <FooterCanalEdge />);
    step(3);
    const calm = coralDots;
    const touch = (type: string) => Object.assign(new MouseEvent(type, CAT), { pointerType: 'touch' });

    fireEvent(document, touch('pointerdown'));
    fireEvent(document.documentElement, touch('pointerleave'));
    step(12);
    expect(coralDots).toBe(calm + 2);

    // And it does not count as a hand that stays there.
    step(60);
    expect(coralDots).toBe(calm);
  });

  it('stays still and deaf to the pointer under reduced motion', () => {
    reduced = true;
    const listen = vi.spyOn(document, 'addEventListener');
    render(() => <FooterCanalEdge />);
    expect(frame).toBeUndefined();
    expect(listen.mock.calls.map(([type]) => type)).not.toContain('pointermove');
  });

  it('lets go of the document when it leaves', () => {
    const listen = vi.spyOn(document, 'addEventListener');
    const { unmount } = render(() => <FooterCanalEdge />);
    const options = listen.mock.calls.find(([type]) => type === 'pointermove')?.[2] as AddEventListenerOptions;
    expect(options.signal?.aborted).toBe(false);
    unmount();
    expect(options.signal?.aborted).toBe(true);
  });
});
