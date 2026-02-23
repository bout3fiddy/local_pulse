import type { ExpansionAnchorRect } from '@/types/expansion';

export interface EventExpansionClipVars {
  top: number;
  right: number;
  bottom: number;
  left: number;
}

export interface AnimationHandle {
  cancel: () => void;
}

interface CssAnimationOptions {
  duration: number;
  easing: 'outCubic' | 'inCubic' | 'outQuad' | 'inQuad';
  delay?: number;
  onComplete?: () => void;
}

export const EVENT_EXPANSION_ANIMATION_MS = {
  openClip: 120,
  closeClip: 95,
  secondaryInDelay: 0,
  secondaryIn: 70,
  secondaryOut: 55,
  closeFade: 80,
} as const;

export function clampClipValue(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

function resolveEasing(easing: CssAnimationOptions['easing']): string {
  switch (easing) {
    case 'outCubic':
      return 'cubic-bezier(0.33, 1, 0.68, 1)';
    case 'inCubic':
      return 'cubic-bezier(0.32, 0, 0.67, 0)';
    case 'outQuad':
      return 'cubic-bezier(0.25, 0.46, 0.45, 0.94)';
    case 'inQuad':
      return 'cubic-bezier(0.55, 0.085, 0.68, 0.53)';
    default:
      return 'ease';
  }
}

function applyStyles(element: HTMLElement, styles: Record<string, string>) {
  for (const [property, value] of Object.entries(styles)) {
    if (property.startsWith('--')) {
      element.style.setProperty(property, value);
      continue;
    }

    if (property === 'opacity') {
      element.style.opacity = value;
      continue;
    }

    if (property === 'transform') {
      element.style.transform = value;
      continue;
    }

    element.style.setProperty(property, value);
  }
}

function createNoopAnimationHandle(): AnimationHandle {
  return {
    cancel: () => undefined,
  };
}

export function animateCssProperties(
  targets: HTMLElement | HTMLElement[] | undefined,
  keyframes: Record<string, [string, string]>,
  options: CssAnimationOptions
): AnimationHandle {
  const resolvedTargets = Array.isArray(targets) ? targets.filter(Boolean) : targets ? [targets] : [];
  if (resolvedTargets.length === 0) {
    return createNoopAnimationHandle();
  }

  const fromStyles: Record<string, string> = {};
  const toStyles: Record<string, string> = {};

  for (const [property, [from, to]] of Object.entries(keyframes)) {
    fromStyles[property] = from;
    toStyles[property] = to;
  }

  const delay = options.delay ?? 0;
  const duration = Math.max(0, options.duration);

  const supportsWebAnimations = resolvedTargets.every(
    (target) => typeof target.animate === 'function'
  );

  if (supportsWebAnimations) {
    let completed = 0;
    const animations = resolvedTargets.map((target) => {
      const animation = target.animate([fromStyles, toStyles], {
        duration,
        delay,
        fill: 'forwards',
        easing: resolveEasing(options.easing),
      });

      animation.onfinish = () => {
        applyStyles(target, toStyles);
        completed += 1;
        if (completed === resolvedTargets.length) {
          options.onComplete?.();
        }
      };

      return animation;
    });

    return {
      cancel: () => {
        animations.forEach((animation) => animation.cancel());
      },
    };
  }

  resolvedTargets.forEach((target) => applyStyles(target, fromStyles));

  const finalFrameTimer = globalThis.setTimeout(() => {
    resolvedTargets.forEach((target) => applyStyles(target, toStyles));
  }, delay);
  const completionTimer = globalThis.setTimeout(() => {
    options.onComplete?.();
  }, delay + duration);

  return {
    cancel: () => {
      globalThis.clearTimeout(finalFrameTimer);
      globalThis.clearTimeout(completionTimer);
    },
  };
}

export function computeClipVars(
  rect: ExpansionAnchorRect,
  viewportWidth: number,
  viewportHeight: number
): EventExpansionClipVars {
  const top = clampClipValue(rect.top, 0, viewportHeight);
  const left = clampClipValue(rect.left, 0, viewportWidth);
  const right = clampClipValue(viewportWidth - (rect.left + rect.width), 0, viewportWidth);
  const bottom = clampClipValue(viewportHeight - (rect.top + rect.height), 0, viewportHeight);
  return { top, right, bottom, left };
}

export function applyClipStyles(
  shellRef: HTMLDivElement | undefined,
  vars: EventExpansionClipVars,
  radiusPx: number,
  borderAlpha: number
) {
  if (!shellRef) return;
  shellRef.style.setProperty('--clip-top', `${vars.top}px`);
  shellRef.style.setProperty('--clip-right', `${vars.right}px`);
  shellRef.style.setProperty('--clip-bottom', `${vars.bottom}px`);
  shellRef.style.setProperty('--clip-left', `${vars.left}px`);
  shellRef.style.setProperty('--clip-radius', `${radiusPx}px`);
  shellRef.style.setProperty('--expansion-border-alpha', `${borderAlpha}`);
}

export function setSecondaryUiVisibility(
  elements: Array<HTMLElement | undefined>,
  visible: boolean
) {
  elements.filter(Boolean).forEach((element) => {
    const el = element as HTMLElement;
    if (visible) {
      el.style.removeProperty('opacity');
      el.style.removeProperty('transform');
      return;
    }
    el.style.opacity = '0';
    el.style.transform = 'translateY(10px)';
  });
}

export function setCloseButtonHiddenTransform(
  closeButtonRef: HTMLButtonElement | undefined,
  visible: boolean
) {
  if (!closeButtonRef) return;
  if (visible) {
    closeButtonRef.style.removeProperty('opacity');
    closeButtonRef.style.removeProperty('transform');
    return;
  }
  closeButtonRef.style.opacity = '0';
  closeButtonRef.style.transform = 'translateY(-6px)';
}
