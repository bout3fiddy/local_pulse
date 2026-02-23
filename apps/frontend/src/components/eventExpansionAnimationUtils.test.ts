import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  animateCssProperties,
  applyClipStyles,
  clampClipValue,
  computeClipVars,
  setCloseButtonHiddenTransform,
  setSecondaryUiVisibility,
} from './eventExpansionAnimationUtils';

describe('eventExpansionAnimationUtils', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('clamps clip values within bounds', () => {
    expect(clampClipValue(-10, 0, 100)).toBe(0);
    expect(clampClipValue(25, 0, 100)).toBe(25);
    expect(clampClipValue(120, 0, 100)).toBe(100);
  });

  it('computes clip vars using viewport dimensions', () => {
    expect(
      computeClipVars(
        {
          top: -20,
          left: 10,
          width: 120,
          height: 300,
        },
        400,
        250
      )
    ).toEqual({
      top: 0,
      left: 10,
      right: 270,
      bottom: 0,
    });
  });

  it('applies clip css variables to shell', () => {
    const shell = document.createElement('div');
    applyClipStyles(shell, { top: 5, right: 10, bottom: 15, left: 20 }, 12, 0.7);

    expect(shell.style.getPropertyValue('--clip-top')).toBe('5px');
    expect(shell.style.getPropertyValue('--clip-right')).toBe('10px');
    expect(shell.style.getPropertyValue('--clip-bottom')).toBe('15px');
    expect(shell.style.getPropertyValue('--clip-left')).toBe('20px');
    expect(shell.style.getPropertyValue('--clip-radius')).toBe('12px');
    expect(shell.style.getPropertyValue('--expansion-border-alpha')).toBe('0.7');
  });

  it('toggles secondary ui visibility styles', () => {
    const detail = document.createElement('div');
    const closeButton = document.createElement('button');

    setSecondaryUiVisibility([detail], false);
    setCloseButtonHiddenTransform(closeButton, false);
    expect(detail.style.opacity).toBe('0');
    expect(detail.style.transform).toBe('translateY(10px)');
    expect(closeButton.style.opacity).toBe('0');
    expect(closeButton.style.transform).toBe('translateY(-6px)');

    setSecondaryUiVisibility([detail], true);
    setCloseButtonHiddenTransform(closeButton, true);
    expect(detail.style.opacity).toBe('');
    expect(detail.style.transform).toBe('');
    expect(closeButton.style.opacity).toBe('');
    expect(closeButton.style.transform).toBe('');
  });

  it('applies timeout-based animations when Web Animations API is unavailable', () => {
    vi.useFakeTimers();
    const element = document.createElement('div');
    const onComplete = vi.fn();

    const handle = animateCssProperties(
      element,
      {
        opacity: ['0', '1'],
        transform: ['translateY(10px)', 'translateY(0px)'],
      },
      {
        duration: 60,
        delay: 20,
        easing: 'outQuad',
        onComplete,
      }
    );

    expect(element.style.opacity).toBe('0');
    expect(element.style.transform).toBe('translateY(10px)');

    vi.advanceTimersByTime(20);
    expect(element.style.opacity).toBe('1');
    expect(element.style.transform).toBe('translateY(0px)');

    vi.advanceTimersByTime(60);
    expect(onComplete).toHaveBeenCalledTimes(1);

    handle.cancel();
  });

  it('uses Web Animations API when available', () => {
    const element = document.createElement('div');
    const cancel = vi.fn();
    const animateMock = vi.fn(() => {
      return {
        cancel,
        onfinish: null as null | (() => void),
      };
    });

    Object.defineProperty(element, 'animate', {
      value: animateMock,
      configurable: true,
    });

    const onComplete = vi.fn();
    const handle = animateCssProperties(
      element,
      {
        opacity: ['0', '1'],
      },
      {
        duration: 40,
        easing: 'inQuad',
        onComplete,
      }
    );

    expect(animateMock).toHaveBeenCalledTimes(1);
    const animation = animateMock.mock.results[0]?.value as { onfinish: null | (() => void) };
    animation.onfinish?.();

    expect(onComplete).toHaveBeenCalledTimes(1);
    expect(element.style.opacity).toBe('1');

    handle.cancel();
    expect(cancel).toHaveBeenCalledTimes(1);
  });
});
